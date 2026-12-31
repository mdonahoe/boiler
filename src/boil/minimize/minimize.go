package minimize

import (
	"bytes"
	"context"
	"fmt"
	"io"
	"io/fs"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"runtime"
	"sort"
	"strings"
	"sync"
	"syscall"
	"time"
)

// Levels, from safest to most aggressive.
const (
	LevelDead      = "dead"      // files and definitions that nothing refers to
	LevelFunctions = "functions" // also any whole file or top-level definition
	LevelBlocks    = "blocks"    // also multi-line blocks inside them
	LevelLines     = "lines"     // also single statements
)

// Options configures Run.
type Options struct {
	Command []string
	Keep    []string // globs for files that must not change
	Level   string
	Limit   time.Duration
	Jobs    int
	SameAs  string // if set, the command must also print what it printed at this commit
}

// file is a tracked text file and which of its lines are still present.
type file struct {
	path    string
	lines   []string
	infos   []lineInfo
	units   []*unit
	weight  []int // 1 for lines holding code, 0 for blank lines and comments
	keep    bool
	mode    fs.FileMode
	parents []string // files that include or import this one
	groups  [][]int  // the #if, #else and #endif lines of each conditional
}

// state records deletions. Values are treated as immutable once shared.
type state struct {
	gone map[string]bool
	dead map[string][]bool
}

func (s *state) clone() *state {
	n := &state{gone: make(map[string]bool, len(s.gone)), dead: make(map[string][]bool, len(s.dead))}
	for k := range s.gone {
		n.gone[k] = true
	}
	for k, v := range s.dead {
		n.dead[k] = v
	}
	return n
}

// span is a run of lines in one file. A whole-file span also removes the file.
type span struct {
	path       string
	start, end int
	whole      bool
	children   []*unit
}

// candidate is a set of deletions to try together.
type candidate struct {
	spans    []span
	weight   int
	priority int // how much code this may free up, if more than its own weight
}

func (c candidate) rank() int { return max(c.weight, c.priority) }

type minimizer struct {
	opts     Options
	root     string
	files    map[string]*file
	paths    []string
	deadline time.Time
	timeout  time.Duration
	env      []string
	expected *string // required stdout, if any

	mu        sync.Mutex
	current   *state
	version   int
	pending   []candidate // accepted since the last clean check
	confirmed *state
	failed    map[string]bool
	trials    int
	accepted  int
	reverted  int
	runErr    error
}

// Run minimizes the git repository containing the current directory, in place.
func Run(opts Options) error {
	if len(opts.Command) == 0 {
		return fmt.Errorf("--minimize needs a test command")
	}
	switch opts.Level {
	case LevelDead, LevelFunctions, LevelBlocks, LevelLines:
	default:
		return fmt.Errorf("unknown level %q (use dead, functions, blocks or lines)", opts.Level)
	}
	if opts.Jobs < 1 {
		opts.Jobs = runtime.NumCPU()
	}
	out, err := exec.Command("git", "rev-parse", "--show-toplevel").Output()
	if err != nil {
		return fmt.Errorf("not in a git repository")
	}
	m := &minimizer{
		opts:     opts,
		root:     strings.TrimSpace(string(out)),
		files:    map[string]*file{},
		deadline: time.Now().Add(opts.Limit),
		current:  &state{gone: map[string]bool{}, dead: map[string][]bool{}},
		failed:   map[string]bool{},
	}
	m.confirmed = m.current
	if err := m.load(); err != nil {
		return err
	}
	if err := remember(opts); err != nil {
		return err
	}
	cache, err := m.cacheDir()
	if err != nil {
		return err
	}
	if m.env, err = installShims(cache); err != nil {
		return err
	}
	lines, count := m.size(m.current)
	fmt.Printf("Start: %d lines of code in %d files\n", lines, count)

	started := time.Now()
	m.timeout = 10 * time.Minute
	if opts.SameAs != "" {
		if err := m.recordExpected(); err != nil {
			return err
		}
		started = time.Now()
	}
	first, err := m.newWorker(m.current)
	if err != nil {
		return err
	}
	defer first.close()
	first.markUnread()
	first.exact = true
	ok, output := first.run()
	unread := first.unread()
	first.close()
	if !ok {
		return fmt.Errorf("the command must pass before minimizing. It ran in a clean copy holding "+
			"only tracked files, so it can't rely on untracked files or absolute paths:\n%s", tail(output, 1500))
	}
	// Leave time at the end for a last clean check.
	elapsed := time.Since(started)
	m.timeout = 3*elapsed + 5*time.Second
	m.deadline = m.deadline.Add(-min(2*elapsed, opts.Limit/4))

	err = m.minimize(unread)
	m.confirm()
	if writeErr := m.writeBack(); writeErr != nil {
		return writeErr
	}
	if m.runErr != nil {
		return m.runErr
	}
	endLines, endCount := m.size(m.current)
	fmt.Printf("Done: %d lines of code in %d files (removed %d lines, %d files; %d of %d trials kept, %d undone)\n",
		endLines, endCount, lines-endLines, count-endCount, m.accepted, m.trials, m.reverted)
	if time.Now().After(m.deadline) {
		fmt.Println("Stopped at the time limit. Run it again to continue.")
	} else {
		fmt.Println("Nothing more can be removed at this level.")
	}
	if m2, s, err := resume(); err == nil {
		m2.suggest(s)
	}
	return err
}

// recordExpected runs the command on the reference commit and keeps its output.
func (m *minimizer) recordExpected() error {
	dir, err := os.MkdirTemp("", "boil_ref_")
	if err != nil {
		return err
	}
	defer os.RemoveAll(dir)
	archive := filepath.Join(dir, "ref.tar")
	export := exec.Command("git", "archive", "-o", archive, m.opts.SameAs)
	export.Dir = m.root
	if out, err := export.CombinedOutput(); err != nil {
		return fmt.Errorf("cannot read commit %s: %s", m.opts.SameAs, out)
	}
	tree := filepath.Join(dir, "tree")
	if err := os.Mkdir(tree, 0755); err != nil {
		return err
	}
	if out, err := exec.Command("tar", "xf", archive, "-C", tree).CombinedOutput(); err != nil {
		return fmt.Errorf("cannot unpack %s: %s", m.opts.SameAs, out)
	}
	w := &worker{m: m, dir: tree, exact: true}
	first, output := w.runOutput()
	if !first {
		return fmt.Errorf("the command fails on the original code at %s:\n%s", m.opts.SameAs, tail(output, 1500))
	}
	if _, second := w.runOutput(); second != output {
		return fmt.Errorf("the command prints something different each time, so its output can't be compared")
	}
	if strings.TrimSpace(output) == "" {
		return fmt.Errorf("the command printed nothing to stdout, so there is nothing to compare")
	}
	m.expected = &output
	return nil
}

func tail(s string, n int) string {
	if len(s) > n {
		return "..." + s[len(s)-n:]
	}
	return s
}

// cacheDir keeps compiled objects between runs, inside .git so that nothing else
// sees them.
func (m *minimizer) cacheDir() (string, error) {
	cmd := exec.Command("git", "rev-parse", "--absolute-git-dir")
	cmd.Dir = m.root
	out, err := cmd.Output()
	if err != nil {
		return "", err
	}
	dir := filepath.Join(strings.TrimSpace(string(out)), "boil-cache")
	var size int64
	entries, _ := os.ReadDir(dir)
	for _, entry := range entries {
		if info, err := entry.Info(); err == nil {
			size += info.Size()
		}
	}
	if size > 2<<30 {
		os.RemoveAll(dir)
	}
	return dir, os.MkdirAll(dir, 0755)
}

var includeRe = regexp.MustCompile(`^\s*(?:#\s*include|import|from|require|use)\b`)

func (m *minimizer) load() error {
	cmd := exec.Command("git", "ls-files", "-z")
	cmd.Dir = m.root
	out, err := cmd.Output()
	if err != nil {
		return err
	}
	for _, path := range strings.Split(string(out), "\x00") {
		if path == "" {
			continue
		}
		info, err := os.Lstat(filepath.Join(m.root, path))
		if err != nil {
			continue // deleted from the working tree already
		}
		f := &file{path: path, mode: info.Mode()}
		for _, glob := range m.opts.Keep {
			full, _ := filepath.Match(glob, path)
			base, _ := filepath.Match(glob, filepath.Base(path))
			if full || base || strings.HasPrefix(path, strings.TrimSuffix(glob, "/")+"/") {
				f.keep = true
			}
		}
		if info.Mode().IsRegular() {
			data, err := os.ReadFile(filepath.Join(m.root, path))
			if err != nil {
				return err
			}
			if bytes.IndexByte(data, 0) < 0 {
				f.lines = strings.SplitAfter(string(data), "\n")
				var starts []int
				if isMakefile(path) {
					f.units = segment(path, f.lines)
					f.lines, starts = splitWords(string(data))
					remapUnits(f.units, starts)
				}
				f.infos = scanBraces(f.lines, isC(path) || embedsC(path, f.lines))
				f.groups = conditionalGroups(f.infos)
				f.weight = make([]int, len(f.lines))
				for i, line := range f.lines {
					text := strings.TrimSpace(line)
					if usesBraces(path) {
						text = f.infos[i].code
					} else if strings.HasPrefix(text, "#") {
						text = ""
					}
					if text != "" {
						f.weight[i] = 1
					}
				}
				if starts != nil {
					// Count each line once, at its first word.
					f.weight = make([]int, len(f.lines))
					for i, start := range starts[:len(starts)-1] {
						if start < starts[i+1] {
							word := strings.TrimSpace(f.lines[start])
							if word != "" && !strings.HasPrefix(word, "#") {
								f.weight[start] = 1
							}
						}
					}
				} else if !f.keep {
					f.units = segment(path, f.lines)
				}
			}
		}
		m.files[path] = f
		m.paths = append(m.paths, path)
	}
	// Find which files include which, by base name.
	byBase := map[string][]*file{}
	for _, f := range m.files {
		base := filepath.Base(f.path)
		byBase[base] = append(byBase[base], f)
	}
	nameRe := regexp.MustCompile(`[\w.+-]+`)
	for _, path := range m.paths {
		for _, line := range m.files[path].lines {
			if !includeRe.MatchString(line) {
				continue
			}
			for _, word := range nameRe.FindAllString(line, -1) {
				for _, target := range byBase[word] {
					target.parents = append(target.parents, path)
				}
			}
		}
	}
	return nil
}

func (m *minimizer) size(s *state) (lines, files int) {
	for _, path := range m.paths {
		f := m.files[path]
		if s.gone[path] || f.keep {
			continue
		}
		files++
		dead := s.dead[path]
		for i, w := range f.weight {
			if dead == nil || !dead[i] {
				lines += w
			}
		}
	}
	return
}

// render returns a file's remaining text.
func (m *minimizer) render(path string, s *state) string {
	f := m.files[path]
	dead := s.dead[path]
	if dead == nil {
		return strings.Join(f.lines, "")
	}
	var b strings.Builder
	for i, line := range f.lines {
		if !dead[i] {
			b.WriteString(line)
		}
	}
	return b.String()
}

// apply returns s with the candidate's deletions added, and their weight.
func (m *minimizer) apply(s *state, c candidate) (*state, int) {
	n := s.clone()
	copied := map[string]bool{}
	weight := 0
	for _, sp := range c.spans {
		f := m.files[sp.path]
		if n.gone[sp.path] {
			continue
		}
		if !copied[sp.path] {
			old := n.dead[sp.path]
			fresh := make([]bool, len(f.lines))
			copy(fresh, old)
			n.dead[sp.path] = fresh
			copied[sp.path] = true
		}
		dead := n.dead[sp.path]
		for i := sp.start; i < sp.end; i++ {
			if !dead[i] {
				dead[i] = true
				weight += f.weight[i]
			}
		}
		if sp.whole {
			n.gone[sp.path] = true
			weight++
		}
	}
	// Never delete only one end of an #if.
	for path := range copied {
		f, dead, old := m.files[path], n.dead[path], s.dead[path]
		for _, group := range f.groups {
			first, last := group[0], group[len(group)-1]
			if n.gone[path] || dead[first] == dead[last] {
				continue
			}
			for _, i := range group {
				if dead[i] && (old == nil || !old[i]) {
					dead[i] = false
					weight -= f.weight[i]
				}
			}
		}
	}
	return n, weight
}

// worker is a scratch copy of the repository. Build output is left in place
// between trials so that builds are incremental.
type worker struct {
	m        *minimizer
	dir      string
	state    *state
	exact    bool // compile with the project's own flags
	extraEnv []string
}

func (m *minimizer) newWorker(s *state) (*worker, error) {
	dir, err := os.MkdirTemp("", "boil_min_")
	if err != nil {
		return nil, err
	}
	w := &worker{m: m, dir: dir, state: s}
	for _, path := range m.paths {
		if !s.gone[path] {
			if err := w.write(path, s); err != nil {
				w.close()
				return nil, err
			}
		}
	}
	// Give every file the same age. Otherwise make may think that a checked-in
	// generated file is older than its source, and try to generate it again.
	when := time.Now().Add(-time.Hour)
	for _, path := range m.paths {
		if !s.gone[path] && m.files[path].mode&os.ModeSymlink == 0 {
			os.Chtimes(filepath.Join(w.dir, path), when, when)
		}
	}
	return w, nil
}

func (w *worker) close() { os.RemoveAll(w.dir) }

func (w *worker) write(path string, s *state) error {
	f := w.m.files[path]
	target := filepath.Join(w.dir, path)
	if err := os.MkdirAll(filepath.Dir(target), 0755); err != nil {
		return err
	}
	if f.mode&fs.ModeSymlink != 0 {
		link, err := os.Readlink(filepath.Join(w.m.root, path))
		if err != nil {
			return err
		}
		os.Remove(target)
		return os.Symlink(link, target)
	}
	if f.lines == nil {
		data, err := os.ReadFile(filepath.Join(w.m.root, path))
		if err != nil {
			return err
		}
		return os.WriteFile(target, data, f.mode.Perm())
	}
	return os.WriteFile(target, []byte(w.m.render(path, s)), f.mode.Perm())
}

// sync updates the scratch copy to match s. Files that include a changed file
// are touched too, since many makefiles don't track headers.
func (w *worker) sync(s *state) error {
	var changed []string
	for _, path := range w.m.paths {
		same := w.state.gone[path] == s.gone[path]
		if same && !s.gone[path] {
			a, b := w.state.dead[path], s.dead[path]
			same = len(a) == len(b) && (len(a) == 0 || &a[0] == &b[0])
			if !same {
				same = w.m.render(path, w.state) == w.m.render(path, s)
			}
		}
		if same {
			continue
		}
		changed = append(changed, path)
		if s.gone[path] {
			os.Remove(filepath.Join(w.dir, path))
		} else if err := w.write(path, s); err != nil {
			return err
		}
	}
	w.state = s
	seen := map[string]bool{}
	now := time.Now()
	for len(changed) > 0 {
		path := changed[0]
		changed = changed[1:]
		for _, parent := range w.m.files[path].parents {
			if !seen[parent] {
				seen[parent] = true
				os.Chtimes(filepath.Join(w.dir, parent), now, now)
				changed = append(changed, parent)
			}
		}
	}
	return nil
}

// clean removes build output. Without this, a library can keep an object whose
// source file was deleted, and the trial would wrongly pass.
func (w *worker) clean() {
	filepath.WalkDir(w.dir, func(path string, entry fs.DirEntry, err error) error {
		if err == nil && !entry.IsDir() {
			if rel, err := filepath.Rel(w.dir, path); err == nil && w.m.files[rel] == nil {
				os.Remove(path)
			}
		}
		return nil
	})
}

func (w *worker) run() (bool, string) {
	ok, output := w.runOutput()
	if ok && w.m.expected != nil && output != *w.m.expected {
		return false, "the output differs from the original:\n" + firstDifference(*w.m.expected, output)
	}
	return ok, output
}

func firstDifference(want, got string) string {
	a, b := strings.Split(want, "\n"), strings.Split(got, "\n")
	for i := range a {
		if i >= len(b) || a[i] != b[i] {
			actual := "(end of output)"
			if i < len(b) {
				actual = b[i]
			}
			return fmt.Sprintf("line %d\n  original: %.300s\n  now:      %.300s", i+1, a[i], actual)
		}
	}
	return "extra lines at the end"
}

// runOutput runs the command. It returns stdout if the command passed, and
// everything it printed if not.
func (w *worker) runOutput() (bool, string) {
	timeout := w.m.timeout
	if !w.exact {
		timeout = max(time.Second, min(timeout, time.Until(w.m.deadline)))
	}
	ctx, cancel := context.WithTimeout(context.Background(), timeout)
	defer cancel()
	cmd := exec.Command(w.m.opts.Command[0], w.m.opts.Command[1:]...)
	cmd.Dir = w.dir
	log, err := os.CreateTemp("", "boil_min_log_")
	if err != nil {
		return false, err.Error()
	}
	defer os.Remove(log.Name())
	defer log.Close()
	// The command may hide build output, so the compiler stand-ins keep their own
	// record of errors.
	compileErrors := log.Name() + ".cc"
	defer os.Remove(compileErrors)
	cmd.Env = append(append([]string{}, w.m.env...), errorsEnv+"="+compileErrors)
	cmd.Env = append(cmd.Env, w.extraEnv...)
	if w.exact {
		cmd.Env = append(cmd.Env, exactEnv+"=1")
	}
	var stdout bytes.Buffer
	cmd.Stdout, cmd.Stderr = log, log
	if w.m.opts.SameAs != "" {
		cmd.Stdout = io.MultiWriter(log, &stdout)
	}
	cmd.WaitDelay = 2 * time.Second // don't wait for background processes holding stdout
	cmd.SysProcAttr = &syscall.SysProcAttr{Setpgid: true}
	if err := cmd.Start(); err != nil {
		return false, err.Error()
	}
	done := make(chan error, 1)
	go func() { done <- cmd.Wait() }()
	select {
	case err = <-done:
	case <-ctx.Done():
		err = ctx.Err()
	}
	// Also stops anything the command left running.
	syscall.Kill(-cmd.Process.Pid, syscall.SIGKILL)
	if err != nil && ctx.Err() != nil {
		<-done
	}
	if err == nil {
		return true, stdout.String()
	}
	data, _ := os.ReadFile(log.Name())
	compiler, _ := os.ReadFile(compileErrors)
	return false, err.Error() + "\n" + string(data) + "\n" + string(compiler)
}

func (m *minimizer) cleanCheck(s *state) (bool, string) {
	w, err := m.newWorker(s)
	if err != nil {
		return false, err.Error()
	}
	defer w.close()
	w.exact = true
	ok, output := w.run()
	if !ok && os.Getenv("BOIL_VERBOSE") != "" {
		fmt.Printf("A clean build with the project's own flags failed:\n%s\n", tail(output, 1500))
	}
	return ok, output
}

// markUnread backdates every file's access time, so that unread can tell which
// ones the command never opened. Most systems update the access time on the
// first read after a write. If this one doesn't, every file looks unread, that
// deletion fails, and the slower passes take over.
func (w *worker) markUnread() {
	past, now := time.Now().Add(-48*time.Hour), time.Now()
	for path := range w.m.files {
		os.Chtimes(filepath.Join(w.dir, path), past, now)
	}
}

func (w *worker) unread() []span {
	var spans []span
	cutoff := time.Now().Add(-24 * time.Hour)
	for _, path := range w.m.paths {
		f := w.m.files[path]
		var info syscall.Stat_t
		if f.keep || f.mode&fs.ModeSymlink != 0 || syscall.Stat(filepath.Join(w.dir, path), &info) != nil {
			continue
		}
		if accessTime(&info).Before(cutoff) {
			spans = append(spans, span{path: path, end: len(f.lines), whole: true})
		}
	}
	return spans
}

func (m *minimizer) expired() bool { return time.Now().After(m.deadline) }

func (c candidate) key() string {
	var b strings.Builder
	for _, s := range c.spans {
		fmt.Fprintf(&b, "%s:%d-%d:%v;", s.path, s.start, s.end, s.whole)
	}
	return b.String()
}

func (m *minimizer) unitSpan(path string, u *unit) span {
	return span{path: path, start: u.start, end: u.end, children: u.children}
}

func (m *minimizer) wholeFile(path string) candidate {
	f := m.files[path]
	c := candidate{spans: []span{{path: path, end: len(f.lines), whole: true}}}
	// Take the lines that include it as well.
	base := filepath.Base(path)
	for _, parent := range f.parents {
		p := m.files[parent]
		if p.keep {
			continue
		}
		for i, line := range p.lines {
			if includeRe.MatchString(line) && strings.Contains(line, base) {
				c.spans = append(c.spans, span{path: parent, start: i, end: i + 1})
			}
		}
	}
	c.spans = append(c.spans, m.mentions(path)...)
	return c
}

// split breaks a failed candidate into smaller ones.
func (m *minimizer) split(c candidate) []candidate {
	if len(c.spans) > 1 {
		if c.spans[0].whole && !c.spans[1].whole {
			return nil // a file and the lines that include it
		}
		half := len(c.spans) / 2
		return []candidate{{spans: c.spans[:half]}, {spans: c.spans[half:]}}
	}
	sp := c.spans[0]
	if sp.whole || m.opts.Level == LevelDead || m.opts.Level == LevelFunctions || len(sp.children) == 0 {
		return nil
	}
	inner := candidate{}
	for _, child := range sp.children {
		if m.opts.Level == LevelBlocks && child.end-child.start < 3 {
			continue
		}
		inner.spans = append(inner.spans, m.unitSpan(sp.path, child))
	}
	if len(inner.spans) == 0 {
		return nil
	}
	return []candidate{inner}
}

// deadUnits finds C definitions that no live code mentions.
// Names in needed are treated as live.
func (m *minimizer) deadUnits(needed map[string]bool) []span {
	s := m.current
	type node struct {
		sp    span
		names []string
		words []string
		live  bool
	}
	definers := map[string][]*node{}
	var nodes, queue []*node
	var words func(names []string)
	words = func(names []string) {
		for _, name := range names {
			for _, n := range definers[name] {
				if !n.live {
					n.live = true
					queue = append(queue, n)
				}
			}
		}
	}
	var roots []string
	for _, path := range m.paths {
		f := m.files[path]
		if s.gone[path] || f.lines == nil {
			continue
		}
		dead := s.dead[path]
		if f.keep || !isC(path) {
			switch filepath.Ext(path) {
			case ".md", ".txt", ".log", ".json", ".html":
				if !f.keep {
					continue
				}
			}
			for i, line := range f.lines {
				if dead == nil || !dead[i] {
					roots = append(roots, wordRe.FindAllString(line, -1)...)
				}
			}
			continue
		}
		for _, u := range f.units {
			weight := 0
			n := &node{sp: m.unitSpan(path, u), names: u.names}
			for i := u.start; i < u.end; i++ {
				if dead == nil || !dead[i] {
					weight += f.weight[i]
					n.words = append(n.words, wordRe.FindAllString(f.infos[i].code, -1)...)
				}
			}
			if weight == 0 {
				continue
			}
			nodes = append(nodes, n)
			if len(u.names) == 0 {
				n.live = true
				queue = append(queue, n)
			}
			for _, name := range u.names {
				definers[name] = append(definers[name], n)
			}
		}
	}
	for name := range needed {
		roots = append(roots, name)
	}
	words(append(roots, "main"))
	for len(queue) > 0 {
		n := queue[len(queue)-1]
		queue = queue[:len(queue)-1]
		words(n.words)
	}
	var found []*node
	for _, n := range nodes {
		if !n.live {
			found = append(found, n)
		}
	}
	// Keep a definition next to its declarations so that splitting keeps them together.
	sort.SliceStable(found, func(i, j int) bool { return found[i].names[0] < found[j].names[0] })
	spans := make([]span, len(found))
	for i, n := range found {
		spans[i] = n.sp
	}
	return spans
}

// unusedFiles finds files with no code left, and files that no live code or
// build file mentions by name.
func (m *minimizer) unusedFiles() []span {
	mentioned := map[string]bool{}
	nameRe := regexp.MustCompile(`[\w+-]+`)
	for _, path := range m.paths {
		f := m.files[path]
		switch filepath.Ext(path) {
		case ".md", ".txt", ".log", ".json", ".html", ".lock":
			continue
		}
		if m.current.gone[path] || f.lines == nil {
			continue
		}
		own := nameRe.FindString(filepath.Base(path))
		for _, word := range nameRe.FindAllString(m.render(path, m.current), -1) {
			if word != own {
				mentioned[word] = true
			}
		}
	}
	var spans []span
	for _, path := range m.paths {
		f := m.files[path]
		if f.keep || m.current.gone[path] {
			continue
		}
		left := 0
		for i, w := range f.weight {
			if dead := m.current.dead[path]; dead == nil || !dead[i] {
				left += w
			}
		}
		if left == 0 || !mentioned[nameRe.FindString(filepath.Base(path))] {
			spans = append(spans, span{path: path, end: len(f.lines), whole: true})
		}
	}
	return spans
}

// try runs the candidate and keeps it if the command passes.
func (m *minimizer) try(w *worker, c candidate) (bool, string) {
	for attempt := 0; attempt < 6; attempt++ {
		m.mu.Lock()
		base, version := m.current, m.version
		next, weight := m.apply(base, c)
		if weight == 0 {
			m.mu.Unlock()
			return true, ""
		}
		m.trials++
		m.mu.Unlock()
		if err := w.sync(next); err != nil {
			m.mu.Lock()
			m.runErr = err
			m.mu.Unlock()
			return false, err.Error()
		}
		if c.spans[0].whole {
			w.clean()
		}
		if ok, output := w.run(); !ok {
			return false, output
		}
		m.mu.Lock()
		if m.version == version {
			m.current = next
			m.version++
			m.accepted++
			m.pending = append(m.pending, c)
			m.mu.Unlock()
			return true, ""
		}
		m.mu.Unlock() // something else was accepted meanwhile: check them together
	}
	return false, ""
}

// confirm checks the accepted deletions with a clean build and the project's own
// compiler flags, and undoes whatever only passed without those.
func (m *minimizer) confirm() {
	for len(m.pending) > 0 {
		if ok, _ := m.cleanCheck(m.current); ok {
			m.confirmed, m.pending = m.current, nil
			break
		}
		if m.expired() {
			// No time to find which one is at fault.
			m.reverted += len(m.pending)
			m.current, m.pending = m.confirmed, nil
			break
		}
		// Find the shortest prefix that fails; its last deletion is at fault.
		low, high := 0, len(m.pending)
		upTo := func(n int) *state {
			s := m.confirmed
			for _, c := range m.pending[:n] {
				s, _ = m.apply(s, c)
			}
			return s
		}
		for high-low > 1 {
			mid := (low + high) / 2
			if ok, _ := m.cleanCheck(upTo(mid)); ok {
				low = mid
			} else {
				high = mid
			}
		}
		m.confirmed = upTo(low)
		m.failed[m.pending[low].key()] = true
		m.reverted++
		m.pending = append([]candidate{}, m.pending[low+1:]...)
		m.current = m.confirmed
		for _, c := range m.pending {
			m.current, _ = m.apply(m.current, c)
		}
		m.version++
	}
	m.writeBack()
}

// writeBack puts the last confirmed state into the real working tree.
func (m *minimizer) writeBack() error {
	real := &worker{m: m, dir: m.root}
	for _, path := range m.paths {
		target := filepath.Join(m.root, path)
		if m.confirmed.gone[path] {
			os.Remove(target)
		} else if m.confirmed.dead[path] != nil {
			text := m.render(path, m.confirmed)
			if old, err := os.ReadFile(target); err == nil && string(old) == text {
				continue
			}
			if err := real.write(path, m.confirmed); err != nil {
				return err
			}
		}
	}
	return nil
}

// drain works through candidates, largest first, splitting the ones that fail.
func (m *minimizer) drain(workers []*worker, queue []candidate) {
	lastReport, lastConfirm := time.Now(), time.Now()
	confirmEvery := max(time.Minute, 2*m.timeout)
	weigh := func(cs []candidate) []candidate {
		var out []candidate
		for _, c := range cs {
			if _, c.weight = m.apply(m.current, c); c.weight > 0 && !m.failed[c.key()] {
				out = append(out, c)
			}
		}
		return out
	}
	queue = weigh(queue)
	for len(queue) > 0 && !m.expired() && m.runErr == nil {
		// Work in batches so that a clean check never races with a trial.
		batchEnd := time.Now().Add(20 * time.Second)
		var wg sync.WaitGroup
		cond := sync.NewCond(&m.mu)
		busy := 0
		for _, w := range workers {
			wg.Add(1)
			go func(w *worker) {
				defer wg.Done()
				for {
					m.mu.Lock()
					for len(queue) == 0 && busy > 0 {
						cond.Wait()
					}
					if len(queue) == 0 || time.Now().After(batchEnd) || m.expired() || m.runErr != nil {
						cond.Broadcast()
						m.mu.Unlock()
						return
					}
					best := 0
					for i := range queue {
						if queue[i].rank() > queue[best].rank() {
							best = i
						}
					}
					c := queue[best]
					queue = append(queue[:best], queue[best+1:]...)
					busy++
					m.mu.Unlock()

					ok, _ := m.try(w, c)

					m.mu.Lock()
					busy--
					if !ok {
						m.failed[c.key()] = true
						queue = append(queue, weigh(m.split(c))...)
					}
					cond.Broadcast()
					m.mu.Unlock()
				}
			}(w)
		}
		wg.Wait()
		if time.Since(lastConfirm) > confirmEvery {
			m.confirm()
			lastConfirm = time.Now()
		}
		if time.Since(lastReport) > time.Minute {
			lines, files := m.size(m.current)
			fmt.Printf("  %d lines, %d files (%d trials, %s left)\n", lines, files, m.trials,
				time.Until(m.deadline).Round(time.Second))
			lastReport = time.Now()
		}
	}
	m.confirm()
}

func (m *minimizer) minimize(unread []span) error {
	var workers []*worker
	defer func() {
		for _, w := range workers {
			w.close()
		}
	}()
	for i := 0; i < m.opts.Jobs; i++ {
		w, err := m.newWorker(m.current)
		if err != nil {
			return err
		}
		workers = append(workers, w)
	}

	m.dropUnread(workers, unread)
	for pass := 1; !m.expired() && m.runErr == nil; pass++ {
		before := m.accepted - m.reverted

		m.dropUncompiled(workers)
		m.dropDead(workers, nil)
		if unused := m.unusedFiles(); len(unused) > 0 {
			m.drain(workers, []candidate{{spans: unused}})
		}
		m.dropDead(workers, nil)

		if m.opts.Level != LevelDead {
			if found := m.switches(); len(found) > 0 {
				kept := m.accepted
				m.drain(workers, found)
				if m.accepted > kept {
					m.dropUncompiled(workers)
					m.dropDead(workers, nil)
				}
			}
			m.dropUnexecuted(workers)
			var queue []candidate
			byName := map[string][]span{}
			for _, path := range m.paths {
				f := m.files[path]
				if f.keep || m.current.gone[path] {
					continue
				}
				queue = append(queue, m.wholeFile(path))
				for _, u := range f.units {
					sp := m.unitSpan(path, u)
					if len(u.names) > 0 {
						last := u.names[len(u.names)-1]
						byName[last] = append(byName[last], sp)
					}
					queue = append(queue, candidate{spans: []span{sp}})
				}
				if isC(path) {
					for _, r := range conditionals(f.infos) {
						queue = append(queue, candidate{spans: []span{{path: path, start: r[0], end: r[1]}}})
					}
				}
			}
			for _, spans := range byName {
				if len(spans) > 1 {
					queue = append(queue, candidate{spans: spans})
				}
			}
			m.drain(workers, queue)
			m.dropDead(workers, nil)
		}
		if m.accepted-m.reverted == before {
			break
		}
		// Later deletions can make earlier failures possible.
		m.failed = map[string]bool{}
	}
	return nil
}

var errorFileRe = regexp.MustCompile(`(?m)^([^\s:]+):\d+:\d+: (?:fatal )?error:`)
var quotedRe = regexp.MustCompile("(?:'|`|\u2018)[^'`\u2018\u2019\\n]+(?:'|\u2019)")

// tryLearning tries to delete all of spans at once. If something was still
// needed, the errors usually say what it was, so it brings that back and tries
// again, which is much quicker than splitting. It returns what it could not
// decide on, which is empty if the last attempt passed.
func (m *minimizer) tryLearning(w *worker, spans []span, namesOf func(span) map[string]bool) []span {
	for len(spans) > 0 && !m.expired() && m.runErr == nil {
		ok, output := m.try(w, candidate{spans: spans})
		if ok {
			return nil
		}
		if os.Getenv("BOIL_VERBOSE") != "" {
			fmt.Printf("Removing %d parts at once failed:\n%s\n", len(spans), tail(output, 1500))
		}
		needed := map[string]bool{}
		for _, quoted := range quotedRe.FindAllString(output, -1) {
			needed[strings.Trim(quoted, "'`\u2018\u2019")] = true
			for _, name := range wordRe.FindAllString(quoted, -1) {
				needed[name] = true
			}
		}
		badFiles := map[string]bool{}
		for _, match := range errorFileRe.FindAllStringSubmatch(output, -1) {
			badFiles[filepath.Clean(match[1])] = true
		}
		var byName, byFile []span
		for _, sp := range spans {
			named := false
			for name := range namesOf(sp) {
				named = named || needed[name]
			}
			if !named {
				byName = append(byName, sp)
			}
			if !badFiles[sp.path] {
				byFile = append(byFile, sp)
			}
		}
		if len(byName) < len(spans) {
			spans = byName
		} else if len(byFile) < len(spans) {
			spans = byFile
		} else {
			return spans
		}
	}
	return spans
}

// definedIn returns the names defined by the unit at sp.
func (m *minimizer) definedIn(sp span) map[string]bool {
	names := map[string]bool{}
	for _, u := range m.files[sp.path].units {
		if u.start == sp.start {
			for _, name := range u.names {
				names[name] = true
			}
		}
	}
	return names
}

func noNames(span) map[string]bool { return nil }

// dropUnread deletes the files that the command never opened.
func (m *minimizer) dropUnread(workers []*worker, unread []span) {
	if len(unread) == 0 {
		return
	}
	// A makefile can need a file to exist without opening it. Try dropping the
	// makefile's mentions of these files too, then without that.
	all := append([]span{}, unread...)
	for _, sp := range unread {
		all = append(all, m.mentions(sp.path)...)
	}
	if ok, _ := m.try(workers[0], candidate{spans: all}); ok {
		return
	}
	left := m.tryLearning(workers[0], unread, func(sp span) map[string]bool {
		return map[string]bool{sp.path: true, "./" + sp.path: true, filepath.Base(sp.path): true}
	})
	if len(left) > 0 {
		m.drain(workers, []candidate{{spans: left}})
	}
}

// dropUncompiled deletes the branches of #if that this build doesn't use.
func (m *minimizer) dropUncompiled(workers []*worker) {
	if m.expired() || m.runErr != nil {
		return
	}
	branches, wrappers := m.uncompiled()
	for _, spans := range [][]span{branches, wrappers} {
		if left := m.tryLearning(workers[0], spans, noNames); len(left) > 0 {
			m.drain(workers, []candidate{{spans: left}})
		}
	}
}

// dropUnexecuted deletes code that the command compiles but never runs.
func (m *minimizer) dropUnexecuted(workers []*worker) {
	if m.expired() || m.runErr != nil {
		return
	}
	blocks, functions := m.unexecuted()
	if m.opts.Level != LevelFunctions && len(blocks) > 0 {
		if left := m.tryLearning(workers[0], blocks, noNames); len(left) > 0 {
			m.drain(workers, []candidate{{spans: left}})
		}
		m.dropDead(workers, nil)
	}
	m.tryLearning(workers[0], functions, m.definedIn)
	m.dropDead(workers, nil)
}

// dropDead repeatedly removes everything that has become unreachable.
// Names in known are not tried.
func (m *minimizer) dropDead(workers []*worker, known map[string]bool) {
	needed := map[string]bool{}
	for name := range known {
		needed[name] = true
	}
	for !m.expired() && m.runErr == nil {
		before := m.accepted - m.reverted
		spans := m.deadUnits(needed)
		if len(spans) == 0 {
			return
		}
		ok, output := m.try(workers[0], candidate{spans: spans})
		if !ok {
			if os.Getenv("BOIL_VERBOSE") != "" {
				fmt.Printf("Removing %d unused definitions failed:\n%s\n", len(spans), tail(output, 1500))
			}
			// Unlike tryLearning, also bring back whatever the needed code uses.
			for _, quoted := range quotedRe.FindAllString(output, -1) {
				for _, name := range wordRe.FindAllString(quoted, -1) {
					needed[name] = true
				}
			}
			if len(m.deadUnits(needed)) < len(spans) {
				continue
			}
			for _, match := range errorFileRe.FindAllStringSubmatch(output, -1) {
				for _, sp := range spans {
					if sp.path == filepath.Clean(match[1]) {
						for name := range m.definedIn(sp) {
							needed[name] = true
						}
					}
				}
			}
			if len(m.deadUnits(needed)) < len(spans) {
				continue
			}
			m.drain(workers, []candidate{{spans: spans}})
		}
		if m.accepted-m.reverted == before {
			return
		}
	}
}
