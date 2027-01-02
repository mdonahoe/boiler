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
	"slices"
	"sort"
	"strconv"
	"strings"
	"sync"
	"syscall"
	"time"
)

// Levels, from safest to most aggressive.
const (
	LevelDead      = "dead"      // files and definitions that nothing refers to
	LevelSwitches  = "switches"  // also features that the project has a macro to leave out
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
	mixed   bool // not C itself, but with C in it, such as a grammar
	mode    fs.FileMode
	guarded int        // the #ifndef before that
	guard   int        // the line with the #define that keeps it from being read twice, or -1
	parents []string   // files that include or import this one
	words   [][]string // the names on each line, filled in by wordsAt
	groups  [][]int    // the #if, #else and #endif lines of each conditional
	tails   [][2]int   // comments that start after some code: that line, and the last line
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
	causes     []string // for Cut: which of the requested names this is deleted for
}

// candidate is a set of deletions to try together.
type candidate struct {
	spans    []span
	weight   int
	priority int // how much code this may free up, if more than its own weight
}

type undone struct {
	c      candidate
	output string
}

func (c candidate) rank() int { return max(c.weight, c.priority) }

type minimizer struct {
	switchTries map[string]int // how often each off switch failed
	opts        Options
	root        string
	files       map[string]*file
	paths       []string
	deadline    time.Time
	final       time.Time     // when the clean checks must be done too
	cleanTime   time.Duration // how long the last clean check took
	timeout     time.Duration
	env         []string
	expected    *string // required stdout, if any

	mu        sync.Mutex
	current   *state
	version   int
	pending   []candidate // accepted since the last clean check
	confirmed *state
	earlier   []step // the confirmed states before this one
	stepped   bool   // whether the confirmed state was ever taken back
	failed    map[string]bool
	trials    int
	accepted  int
	reverted  int
	runErr    error
	started   time.Time
	leftovers []span                  // not worth splitting up until the end of a pass
	unseen    map[string]map[int]bool // lines that no compile gets to see
	targets   []string                // what the command asked make for
	postponed []span                  // files to try deleting once there is less to build
	missing   []string                // tracked files that are gone already
	undone    []undone                // large deletions that only passed without the project's own flags
	learned   map[string]bool         // names that looked unused but turned out to be needed
	scratch   []string                // directories to remove if interrupted
	used      map[string]string       // how the compiler gets to see each file, if known
}

// Run minimizes the git repository containing the current directory, in place.
func Run(opts Options) error {
	if len(opts.Command) == 0 {
		return fmt.Errorf("--minimize needs a test command")
	}
	switch opts.Level {
	case LevelDead, LevelSwitches, LevelFunctions, LevelBlocks, LevelLines:
	default:
		return fmt.Errorf("unknown level %q (use dead, switches, functions, blocks or lines)", opts.Level)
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
		learned:  map[string]bool{},
		started:  time.Now(),

		switchTries: map[string]int{},
	}
	m.confirmed = m.current
	defer m.saveOnSignal()()
	if err := m.load(); err != nil {
		return err
	}
	s, err := remember(opts)
	if err != nil {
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
	reused := opts.SameAs != "" && s.Expected != ""
	if reused {
		m.expected = &s.Expected
	} else if opts.SameAs != "" {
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
	trace, err := os.MkdirTemp("", "boil_trace_")
	if err != nil {
		return err
	}
	defer os.RemoveAll(trace)
	first.extraEnv = []string{traceEnv + "=" + trace}
	ok, output := first.run()
	if !ok && reused {
		// The check may print something else since the original was last run.
		if err := m.recordExpected(); err != nil {
			return err
		}
		started = time.Now()
		ok, output = first.run()
	}
	m.note("first clean check done")
	unread := first.unread()
	if dir, err := filepath.EvalSymlinks(first.dir); err == nil {
		m.notice(dir, readTrace(trace))
		m.targets = readTargets(trace)
	}
	s.Used = m.used
	first.close()
	if !ok {
		return fmt.Errorf("the command must pass before minimizing. It ran in a clean copy holding "+
			"only tracked files, so it can't rely on untracked files or absolute paths:\n%s", tail(output, 1500))
	}
	// Leave time at the end for a last clean check.
	elapsed := time.Since(started)
	m.timeout = 3*elapsed + 5*time.Second
	m.final = m.deadline
	m.deadline = m.deadline.Add(-min(max(2*elapsed, 15*time.Second), opts.Limit/4))
	if m.expected != nil {
		s.Expected = *m.expected
	}
	s.CheckTime = elapsed
	if err := s.save(); err != nil {
		return err
	}

	err = m.minimize(unread)
	m.confirm()
	m.verify()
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
	if endCount == count {
		m.explainFiles()
	}
	s.Learned = nil
	for name := range m.learned {
		s.Learned = append(s.Learned, name)
	}
	sort.Strings(s.Learned)
	if err := s.save(); err != nil {
		return err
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
			m.missing = append(m.missing, path)
			continue // deleted from the working tree already
		}
		f := &file{path: path, mode: info.Mode(), guard: -1}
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
				f.mixed = !isMakefile(path) && embedsC(path, f.lines)
				f.infos = scanBraces(f.lines, isC(path) || f.mixed)
				if isC(path) {
					f.guarded, f.guard = f.findGuard()
				}
				if !isMakefile(path) { // where dir/*.o isn't a comment
					f.groups = conditionalGroups(f.infos)
					f.tails = commentTails(f.infos)
				}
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
			for _, at := range group {
				for i := at; i < f.directiveEnd(at); i++ {
					if dead[i] && (old == nil || !old[i]) {
						dead[i] = false
						weight -= f.weight[i]
					}
				}
			}
		}
		// A header without its guard only causes trouble later.
		if at := f.guard; at >= 0 && !n.gone[path] && dead[at] && !dead[f.guarded] && (old == nil || !old[at]) {
			dead[at] = false
			weight -= f.weight[at]
		}
		// Nor only one end of a comment, which would hide the code after it.
		for _, tail := range f.tails {
			first, last := tail[0], tail[1]
			if n.gone[path] {
				break
			}
			if f.infos[last].code != "" && dead[first] != dead[last] {
				for _, i := range tail {
					if dead[i] && (old == nil || !old[i]) {
						dead[i] = false
						weight -= f.weight[i]
					}
				}
			}
			for i := first + 1; i < last || (i == last && f.infos[i].code == ""); i++ {
				dead[i] = dead[first]
			}
		}
	}
	return n, weight
}

// worker is a scratch copy of the repository. Build output is left in place
// between trials so that builds are incremental.
type worker struct {
	m       *minimizer
	dir     string
	state   *state
	exact   bool // compile with the project's own flags
	fresh   bool // delete what was built before each trial
	patient bool // allow for a build where much has to be compiled again
	// keepGoing makes a build report the errors in every file, not just the first.
	keepGoing bool
	extraEnv  []string
}

func (m *minimizer) newWorker(s *state) (*worker, error) {
	dir, err := os.MkdirTemp("", "boil_min_")
	if err != nil {
		return nil, err
	}
	m.mu.Lock()
	m.scratch = append(m.scratch, dir)
	m.mu.Unlock()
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
	if w.patient || w.exact {
		timeout = max(timeout, time.Minute)
	}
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
	if w.keepGoing {
		cmd.Env = append(cmd.Env, keepGoingEnv+"=-k")
	}
	var stdout bytes.Buffer
	cmd.Stdout, cmd.Stderr = log, log
	if w.m.opts.SameAs != "" {
		cmd.Stdout = io.MultiWriter(log, &stdout)
	}
	cmd.WaitDelay = 2 * time.Second // don't wait for background processes holding stdout
	cmd.SysProcAttr = &syscall.SysProcAttr{Setsid: true}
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
	// Also stops anything the command left running. That may be in a group of its
	// own, as timeout(1) makes one, but it is still in the same session.
	syscall.Kill(-cmd.Process.Pid, syscall.SIGKILL)
	exec.Command("pkill", "-KILL", "-s", strconv.Itoa(cmd.Process.Pid)).Run()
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

// cleanCheck builds a state from nothing with the project's own flags, and then
// repeats the command, as a program that reads memory it never set may fail only
// sometimes.
func (m *minimizer) cleanCheck(s *state) (bool, string) { return m.checkOften(s, 5, 2*time.Second) }

// checkOften is cleanCheck with up to so many runs, or fewer once the repeats
// have taken longer than patience.
func (m *minimizer) checkOften(s *state, runs int, patience time.Duration) (bool, string) {
	w, err := m.newWorker(s)
	if err != nil {
		return false, err.Error()
	}
	defer w.close()
	w.exact = true
	started := time.Now()
	ok, output := w.run()
	ran := 1
	for again := time.Now(); ok && ran < runs && time.Since(again) < patience; ran++ {
		ok, output = w.run()
	}
	m.cleanTime = time.Since(started)
	m.note("clean check, %d runs: %v", ran, ok)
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

// note prints progress in verbose mode.
func (m *minimizer) note(format string, args ...any) {
	if os.Getenv("BOIL_VERBOSE") != "" {
		fmt.Printf("[%.1fs] %s\n", time.Since(m.started).Seconds(), fmt.Sprintf(format, args...))
	}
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
			if includeRe.MatchString(line) && strings.Contains(line, base) && !isSystemInclude(line) {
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
		kind  byte // 'f' for a function, 'm' for a macro, 's' for a struct
	}
	global := map[string][]*node{}
	private := map[string]map[string][]*node{} // by file
	macros := map[string][]*node{}             // the private ones, which headers included after them can see
	var nodes, queue []*node
	// The words of a struct can't mention a function: a member may have the same name.
	from := byte(0)
	mark := func(found []*node) {
		for _, n := range found {
			if !n.live && !(from == 's' && n.kind == 'f') {
				n.live = true
				queue = append(queue, n)
			}
		}
	}
	words := func(path string, names []string) {
		for _, name := range names {
			if filepath.Ext(path) != ".c" {
				mark(macros[name])
			}
			own := private[path][name]
			mark(own)
			hidden := false // whether a static function hides any other of that name
			for _, n := range own {
				hidden = hidden || m.isStatic(n.sp)
			}
			if !hidden {
				mark(global[name])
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
		// Nothing is known about code that the compiler doesn't see as it is, such as a template.
		if f.keep || !isC(path) || (m.used != nil && m.used[path] == "") {
			if isDoc(path) && !f.keep {
				continue
			}
			for i := range f.lines {
				if dead == nil || !dead[i] {
					roots = append(roots, f.wordsAt(i)...)
				}
			}
			continue
		}
		alone := m.used[path] == usedItself && len(f.parents) == 0 && filepath.Ext(path) == ".c"
		private[path] = map[string][]*node{}
		for _, u := range f.units {
			weight := 0
			n := &node{sp: m.unitSpan(path, u), names: u.names}
			for i := u.start; i < u.end; i++ {
				if dead == nil || !dead[i] {
					weight += f.weight[i]
					if !m.unseen[path][i] {
						n.words = append(n.words, f.namesAt(i)...)
					}
				}
			}
			if weight == 0 {
				continue
			}
			n.kind = f.kindOf(u)
			nodes = append(nodes, n)
			if len(u.names) == 0 {
				n.live = true
				queue = append(queue, n)
			}
			own := alone && isPrivate(f.infos[u.start:u.end])
			for _, name := range u.names {
				if own {
					private[path][name] = append(private[path][name], n)
					if n.kind == 'm' {
						macros[name] = append(macros[name], n)
					}
				} else {
					global[name] = append(global[name], n)
				}
			}
		}
	}
	for name := range needed {
		roots = append(roots, name)
	}
	words("", append(roots, "main"))
	for name := range needed {
		for path := range private {
			mark(private[path][name])
		}
	}
	for len(queue) > 0 {
		n := queue[len(queue)-1]
		queue = queue[:len(queue)-1]
		from = n.kind
		words(n.sp.path, n.words)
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

// isPrivate reports whether a top-level C unit can only be used in its own file,
// if nothing includes that.
func isPrivate(infos []lineInfo) bool {
	for _, info := range infos {
		if info.code != "" {
			return info.directive || strings.HasPrefix(info.code, "static") || strings.HasPrefix(info.code, "typedef")
		}
	}
	return false
}

// unusedFiles finds files with no code left, and files that no live code or
// build file mentions by name.
func (m *minimizer) unusedFiles() []span {
	mentioned := map[string]bool{}
	nameRe := regexp.MustCompile(`[\w+-]+`)
	for _, path := range m.paths {
		f := m.files[path]
		if isDoc(path) || filepath.Ext(path) == ".lock" {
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

// touchesBuild reports whether c changes a makefile, which can mean that
// everything is built again.
func touchesBuild(c candidate) bool {
	for _, sp := range c.spans {
		if isMakefile(sp.path) {
			return true
		}
	}
	return false
}

// sample shows what a trial of a single part is about.
func (m *minimizer) sample(c candidate) string {
	if len(c.spans) != 1 {
		return ""
	}
	sp := c.spans[0]
	if sp.start >= sp.end {
		return ", " + sp.path // an empty file
	}
	line := sp.start
	for line < sp.end-1 && m.files[sp.path].infos != nil && m.files[sp.path].infos[line].code == "" {
		line++
	}
	return fmt.Sprintf(", %s:%d %.50s", sp.path, line+1, strings.TrimSpace(m.files[sp.path].lines[line]))
}

// try runs the candidate and keeps it if the command passes.
func (m *minimizer) try(w *worker, c candidate) (bool, string) {
	for attempt := 0; attempt < 6; attempt++ {
		if ok, raced, output := m.tryOnce(w, c); !raced {
			return ok, output
		}
	}
	return false, ""
}

// tryOnce is like try, but if something else was accepted meanwhile, it only
// reports that. Then c has passed but isn't kept, as the two may not go together.
func (m *minimizer) tryOnce(w *worker, c candidate) (ok, raced bool, output string) {
	m.mu.Lock()
	version := m.version
	next, weight := m.apply(m.current, c)
	if weight == 0 {
		m.mu.Unlock()
		return true, false, ""
	}
	m.trials++
	m.mu.Unlock()
	if err := w.sync(next); err != nil {
		m.mu.Lock()
		m.runErr = err
		m.mu.Unlock()
		return false, false, err.Error()
	}
	// What was made from a deleted file must go too, and make doesn't notice when only
	// a rule has changed.
	if w.fresh || slices.ContainsFunc(c.spans, func(sp span) bool { return sp.whole || isMakefile(sp.path) }) {
		w.clean()
	}
	w.patient = weight > 1000 || len(c.spans) > 50 || touchesBuild(c)
	ok, output = w.run()
	m.note("trial of %d lines in %d parts: %v%s", weight, len(c.spans), ok, m.sample(c))
	if !ok {
		return false, false, output
	}
	m.mu.Lock()
	defer m.mu.Unlock()
	if m.version != version {
		return true, true, ""
	}
	m.current = next
	m.version++
	m.accepted++
	m.pending = append(m.pending, c)
	return true, false, ""
}

// A step is a confirmed state, and what was deleted after it to get the next one.
type step struct {
	state *state
	then  []candidate
}

// accept makes next the confirmed state. These deletions lead to it.
func (m *minimizer) accept(next *state, by []candidate) {
	m.mu.Lock()
	defer m.mu.Unlock()
	m.earlier = append(m.earlier, step{m.confirmed, append([]candidate{}, by...)})
	m.confirmed = next
}

// stepBack returns to the confirmed state before this one, which turned out to
// fail sometimes. What was deleted since is to be confirmed again.
func (m *minimizer) stepBack() {
	m.mu.Lock()
	defer m.mu.Unlock()
	last := m.earlier[len(m.earlier)-1]
	m.earlier = m.earlier[:len(m.earlier)-1]
	m.confirmed, m.stepped = last.state, true
	m.pending = append(append([]candidate{}, last.then...), m.pending...)
	m.note("the confirmed state fails sometimes: back to the one before")
}

// verify checks the result more often than the states on the way to it.
func (m *minimizer) verify() {
	for len(m.earlier) > 0 && m.runErr == nil {
		if ok, _ := m.checkOften(m.confirmed, 12, min(max(5*time.Second, time.Until(m.final)/2), 20*time.Second)); ok {
			break
		}
		m.stepBack()
		m.confirm()
	}
}

// confirm checks the accepted deletions with a clean build and the project's own
// compiler flags, and undoes whatever only passed without those.
func (m *minimizer) confirm() {
	why := ""
	for len(m.pending) > 0 {
		ok, output := m.cleanCheck(m.current)
		if ok {
			m.accept(m.current, m.pending)
			m.pending = nil
			break
		}
		why = output
		if time.Now().Add(6 * m.cleanTime).After(m.final) {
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
			if ok, output := m.cleanCheck(upTo(mid)); ok {
				low = mid
			} else {
				high, why = mid, output
			}
		}
		if low > 0 {
			m.accept(upTo(low), m.pending[:low])
		} else if len(m.earlier) > 0 {
			// Perhaps this deletion isn't at fault, but one that passed by luck.
			if ok, _ := m.cleanCheck(m.confirmed); !ok {
				m.stepBack()
				continue
			}
		}
		m.failed[m.pending[low].key()] = true
		m.reverted++
		if len(m.pending[low].spans) > 1 {
			m.undone = append(m.undone, undone{m.pending[low], why})
		}
		m.pending = append([]candidate{}, m.pending[low+1:]...)
		m.current = m.confirmed
		for _, c := range m.pending {
			m.current, _ = m.apply(m.current, c)
		}
		m.version++
	}
	m.writeTree(false)
}

// redo finds which part of an undone deletion was at fault, and does the rest. It
// works like narrowDown, but each try is a clean build.
func (m *minimizer) redo() {
	type attempt struct {
		spans []span
		tried bool
	}
	list := m.undone
	m.undone = nil
	for _, u := range list {
		_, total := m.apply(m.current, u.c)
		queue := []attempt{{u.c.spans, true}}
		output := u.output
		for tries := 0; len(queue) > 0 && tries < 10 && !m.expired(); {
			next := queue[0]
			queue = queue[1:]
			if !next.tried {
				state, lines := m.apply(m.current, candidate{spans: next.spans})
				if lines < max(50, total/50) {
					m.leftovers = append(m.leftovers, next.spans...)
					continue
				}
				tries++
				var ok bool
				ok, output = m.cleanCheck(state)
				m.note("clean trial of %d lines in %d parts: %v", lines, len(next.spans), ok)
				if ok {
					m.keep(candidate{spans: next.spans})
					m.accept(m.current, m.pending)
					m.pending = nil
					m.writeTree(false)
					continue
				}
			}
			if len(next.spans) < 2 {
				continue
			}
			state, _ := m.apply(m.current, candidate{spans: next.spans})
			guilty, _ := m.newBlamer(state, next.spans, m.definedIn).blame(output)
			var first, second []span
			for i, sp := range next.spans {
				if guilty[i] || (len(guilty) == 0 && i < len(next.spans)/2) {
					second = append(second, sp)
				} else {
					first = append(first, sp)
				}
			}
			if len(first) == 0 {
				first, second = second[:len(second)/2], second[len(second)/2:]
			}
			queue = append([]attempt{{spans: first}}, append(queue, attempt{spans: second})...)
		}
	}
}

// writeBack puts the last confirmed state into the real working tree, for good.
func (m *minimizer) writeBack() error { return m.writeTree(true) }

// writeTree does that. Until the last time it leaves files without lines to read
// (symlinks, binary files), as the working tree has the only copy of them.
func (m *minimizer) writeTree(last bool) error {
	real := &worker{m: m, dir: m.root}
	for _, path := range m.paths {
		target := filepath.Join(m.root, path)
		whole := m.files[path].lines == nil || m.files[path].mode&fs.ModeSymlink != 0
		if m.confirmed.gone[path] {
			if last || !whole {
				os.Remove(target)
			}
		} else if m.confirmed.dead[path] != nil {
			text := m.render(path, m.confirmed)
			if old, err := os.ReadFile(target); err == nil && string(old) == text {
				continue
			}
			if err := real.write(path, m.confirmed); err != nil {
				return err
			}
		} else if m.stepped && !whole {
			// An earlier call may have deleted some of it.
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
	// What passed while something else was accepted. These go together in one trial.
	var passed []candidate
	for len(queue)+len(passed) > 0 && !m.expired() && m.runErr == nil {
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
					for len(queue)+len(passed) == 0 && busy > 0 {
						cond.Wait()
					}
					if len(queue)+len(passed) == 0 || time.Now().After(batchEnd) || m.expired() || m.runErr != nil {
						cond.Broadcast()
						m.mu.Unlock()
						return
					}
					var parts []candidate
					if len(passed) >= len(workers)-1 || len(queue) == 0 {
						parts, passed = passed, nil
					} else {
						best := 0
						for i := range queue {
							if queue[i].rank() > queue[best].rank() {
								best = i
							}
						}
						parts = []candidate{queue[best]}
						queue = append(queue[:best], queue[best+1:]...)
					}
					busy++
					m.mu.Unlock()

					var c candidate
					for _, part := range parts {
						c.spans = append(c.spans, part.spans...)
					}
					ok, raced, _ := m.tryOnce(w, c)

					m.mu.Lock()
					busy--
					if raced {
						passed = append(passed, parts...)
					} else if !ok && len(parts) > 1 {
						queue = append(queue, weigh(parts)...)
					} else if !ok {
						m.failed[c.key()] = true
						queue = append(queue, weigh(m.split(c))...)
					}
					cond.Broadcast()
					m.mu.Unlock()
				}
			}(w)
		}
		wg.Wait()
		if time.Since(lastConfirm) > min(confirmEvery, max(20*time.Second, 15*m.cleanTime)) {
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

	m.note("made %d scratch copies", len(workers))
	m.dropUnread(workers, unread)
	m.dropUncompiledFiles(workers)
	for pass := 1; !m.expired() && m.runErr == nil; pass++ {
		before := m.accepted - m.reverted
		m.learned = map[string]bool{}

		// The cheapest large deletions come first, so that there is less to build.
		switch m.opts.Level {
		case LevelDead:
			m.dropDead(workers)
			m.dropUnlinked(workers)
		case LevelSwitches:
			m.dropDead(workers)
			m.useOffSwitches(workers, m.offSwitches())
			m.dropDead(workers)
			m.dropUnlinked(workers)
		default:
			// The next step settles every #if, so look for the switches first. Trying
			// them is quicker once there is less to build.
			switches := m.offSwitches()
			m.dropUnused(workers)
			m.useOffSwitches(workers, switches)
			m.dropDead(workers)
		}
		m.dropPostponed(workers)
		m.dropFiles(workers)
		m.confirm() // so that this much is safe
		var wrappers []span
		if m.opts.Level == LevelDead || m.opts.Level == LevelSwitches {
			wrappers = m.dropUncompiled(workers)
		}
		m.dropDead(workers)
		if unused := m.unusedFiles(); len(unused) > 0 {
			m.drain(workers, []candidate{{spans: unused}})
		}
		m.dropDead(workers)

		if m.opts.Level != LevelDead && m.opts.Level != LevelSwitches {
			if found := m.switches(); len(found) > 0 {
				kept := m.accepted
				m.drain(workers, found)
				if m.accepted > kept {
					wrappers = append(wrappers, m.dropUncompiled(workers)...)
					m.dropDead(workers)
				}
			}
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
			m.dropDead(workers)
		}
		// Last, as this saves few lines: the #if lines around code that is always used.
		m.leftovers = append(m.leftovers, m.tryLearning(workers[0], wrappers, noNames)...)
		if len(m.leftovers) > 0 {
			m.drain(workers, []candidate{{spans: m.leftovers}})
			m.leftovers = nil
		}
		m.confirm()
		if m.accepted-m.reverted == before {
			break
		}
		// Later deletions can make earlier failures possible.
		m.failed = map[string]bool{}
	}
	return nil
}

var complaintRe = regexp.MustCompile(`error:|undefined reference|No rule|implicit declaration|multiple definition|conflicting types|Undefined symbols|referenced from`)
var hintRe = regexp.MustCompile(`; did you mean .*`)

// quotedNames returns what the errors in output name, whole and word by word.
// Warnings are left out: an ordinary build may print thousands of them.
func quotedNames(output string) map[string]bool {
	names := map[string]bool{}
	for _, line := range strings.Split(output, "\n") {
		if !complaintRe.MatchString(line) {
			continue
		}
		for _, quoted := range quotedRe.FindAllString(hintRe.ReplaceAllString(line, ""), -1) {
			names[strings.Trim(quoted, "'`\u2018\u2019")] = true
			for _, name := range wordRe.FindAllString(quoted, -1) {
				names[name] = true
			}
		}
	}
	return names
}

func overlaps(a, b map[string]bool) bool {
	for name := range a {
		if b[name] {
			return true
		}
	}
	return false
}

var commonWords = map[string]bool{
	"static": true, "extern": true, "inline": true, "const": true, "struct": true, "union": true, "enum": true,
	"typedef": true, "define": true, "void": true, "int": true, "char": true, "long": true, "short": true,
	"unsigned": true, "signed": true, "double": true, "float": true, "size_t": true, "else": true, "if": true,
}

var errorFileRe = regexp.MustCompile(`(?m)^(?:\S*ld: )?([^\s:]+):(?:\d+:\d+: (?:fatal )?error:|\(\.text)`)
var quotedRe = regexp.MustCompile("(?:'|`|\u2018)[^'`\u2018\u2019\\n]+(?:'|\u2019)")

// withMatchingBrackets leaves out the spans that would delete only one of a pair of
// brackets, as can happen around an #if.
func (m *minimizer) withMatchingBrackets(spans []span) (good []span) {
	for _, sp := range spans {
		f := m.files[sp.path]
		depth := 0
		for i := sp.start; i < sp.end; i++ {
			if m.alive(sp.path, i) {
				depth += f.infos[i].net
			}
		}
		if depth == 0 {
			good = append(good, sp)
		} else {
			m.note("brackets don't match in %s:%d-%d", sp.path, sp.start+1, sp.end)
		}
	}
	return good
}

// tryLearning tries to delete all of spans at once. If something was still
// needed, the errors usually say what it was, so it brings that back and tries
// again, which is much quicker than splitting. It returns what it could not
// decide on, which is empty if the last attempt passed.
func (m *minimizer) tryLearning(w *worker, spans []span, namesOf func(span) map[string]bool) []span {
	w.keepGoing = true
	defer func() { w.keepGoing = false }()
	for len(spans) > 0 && !m.expired() && m.runErr == nil {
		ok, output := m.try(w, candidate{spans: spans})
		if ok {
			return nil
		}
		m.explain(fmt.Sprintf("Removing %d parts at once failed", len(spans)), output)
		guilty, _ := m.newBlamer(w.state, spans, namesOf).in(w).blame(output)
		if len(guilty) == 0 {
			return spans
		}
		spans = m.without(spans, guilty)
	}
	return spans
}

// explain prints why a trial failed in verbose mode.
func (m *minimizer) explain(what, output string) {
	if os.Getenv("BOIL_VERBOSE") == "" {
		return
	}
	fmt.Printf("%s:\n%s\n", what, summarize(output))
	if dir := os.Getenv("BOIL_FAILURES"); dir != "" {
		os.WriteFile(filepath.Join(dir, fmt.Sprintf("%05.0f.txt", 10*time.Since(m.started).Seconds())), []byte(what+"\n"+output), 0644)
	}
}

// withoutUses returns the spans in kept, minus any that define something used by
// the spans left out of it.
func (m *minimizer) withoutUses(all, kept []span) []span {
	type place struct {
		path  string
		start int
	}
	deleting := map[place]bool{}
	for _, sp := range kept {
		deleting[place{sp.path, sp.start}] = true
	}
	definers := map[string][]span{}
	for _, sp := range kept {
		for name := range m.definedIn(sp) {
			definers[name] = append(definers[name], sp)
		}
	}
	var back []span
	for _, sp := range all {
		if !deleting[place{sp.path, sp.start}] {
			back = append(back, sp)
		}
	}
	for len(back) > 0 {
		sp := back[0]
		back = back[1:]
		if !isC(sp.path) {
			continue
		}
		for i := sp.start; i < sp.end; i++ {
			if m.unseen[sp.path][i] {
				continue
			}
			for _, word := range m.files[sp.path].wordsAt(i) {
				for _, used := range definers[word] {
					at := place{used.path, used.start}
					if deleting[at] && (used.path == sp.path || !m.isStatic(used)) {
						delete(deleting, at)
						back = append(back, used)
					}
				}
			}
		}
	}
	var left []span
	for _, sp := range kept {
		if deleting[place{sp.path, sp.start}] {
			left = append(left, sp)
		}
	}
	return left
}

// isStatic reports whether a definition is private to its .c file.
func (m *minimizer) isStatic(sp span) bool {
	if filepath.Ext(sp.path) != ".c" {
		return false
	}
	for i := sp.start; i < sp.end; i++ {
		if code := m.files[sp.path].infos[i].code; code != "" {
			return strings.HasPrefix(code, "static")
		}
	}
	return false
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

// explainFiles says why no file could be dropped, if most of them aren't code.
// Only a person can tell that what reads them isn't needed.
func (m *minimizer) explainFiles() {
	var odd []string
	left := 0
	for _, path := range m.paths {
		if m.current.gone[path] || m.files[path].keep {
			continue
		}
		left++
		if !isC(path) {
			odd = append(odd, path)
		}
	}
	if len(odd) > 200 && len(odd) > left/2 {
		fmt.Printf("Note: no files could be dropped, as the command reads %d that aren't C, such as %s. "+
			"If a step goes through every file, say for a checksum or version number, take it out of the build and run this again.\n",
			len(odd), odd[len(odd)/2])
	}
}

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

// dropFiles deletes files that earlier deletions made useless: those with no code
// left in them, along with what includes or builds them, and those that the
// command no longer opens.
func (m *minimizer) dropFiles(workers []*worker) {
	if m.expired() || m.runErr != nil {
		return
	}
	empty := m.emptyFiles()
	m.note("found %d files with no code left", len(empty))
	m.dropAll(workers, empty)
	var hollow []string
	for _, path := range m.paths {
		if m.isHollow(path) {
			hollow = append(hollow, path)
		}
	}
	m.note("found %d .c files with no functions left", len(hollow))
	m.dropAll(workers, hollow)
	m.dropOthers(workers)
}

// isHollow reports whether a .c file has no function left, so that the program
// may do without it.
func (m *minimizer) isHollow(path string) bool {
	f := m.files[path]
	if extension(path) != ".c" || f.keep || f.infos == nil || m.current.gone[path] || m.used[path] != usedItself {
		return false
	}
	for _, u := range f.units {
		if f.kindOf(u) == 'f' && isDefinition(f.infos[u.start:u.end]) && m.weightOf(m.unitSpan(path, u)) > 0 {
			return false
		}
	}
	return true
}

// dropAll deletes as many of these files as it can, with the lines that name them.
func (m *minimizer) dropAll(workers []*worker, empty []string) {
	groups := [][]string{empty}
	for len(groups) > 0 && !m.expired() && m.runErr == nil {
		group := groups[0]
		groups = groups[1:]
		if len(group) == 0 {
			continue
		}
		c := candidate{}
		for _, path := range group {
			c.spans = append(c.spans, m.wholeFile(path).spans...)
		}
		ok, output := m.try(workers[0], c)
		if ok {
			continue
		}
		if os.Getenv("BOIL_VERBOSE") != "" {
			fmt.Println(summarize(output))
		}
		names := quotedNames(output)
		badFiles := map[string]bool{}
		for _, match := range errorFileRe.FindAllStringSubmatch(output, -1) {
			badFiles[filepath.Clean(match[1])] = true
		}
		var rest []string
		for _, path := range group {
			base := filepath.Base(path)
			object := strings.TrimSuffix(base, filepath.Ext(base)) + ".o"
			defines := false
			for _, u := range m.files[path].units {
				for _, name := range u.names {
					defines = defines || names[name]
				}
			}
			if !defines && !names[path] && !names[base] && !names[object] && !names[strings.TrimSuffix(path, filepath.Ext(path))+".o"] && !badFiles[path] {
				rest = append(rest, path)
			}
		}
		if len(rest) < len(group) {
			groups = append(groups, rest)
		} else if len(group) > 1 {
			// The errors don't say which one matters, so narrow it down.
			groups = append(groups, group[:len(group)/2], group[len(group)/2:])
		}
	}

}

// dropOthers deletes the files that the program no longer needs in other ways.
func (m *minimizer) dropOthers(workers []*worker) {
	for _, c := range m.generatedHeaders() {
		if m.expired() || m.runErr != nil {
			return
		}
		ok, output := m.try(workers[0], c)
		if !ok && os.Getenv("BOIL_VERBOSE") != "" {
			fmt.Println(summarize(output))
		}
	}

	w, err := m.newWorker(m.current)
	if err != nil || m.expired() {
		return
	}
	defer w.close()
	w.markUnread()
	w.patient = true
	if ok, _ := w.runOutput(); ok {
		unread := w.unread()
		m.note("found %d files that aren't opened any more", len(unread))
		m.dropUnread(workers, unread)
	}
}

var quotedIncludeRe = regexp.MustCompile(`^\s*#\s*include\s*"([^"]+)"`)

// generatedHeaders returns, for each included header that the build makes, the
// lines that include it and the makefile text that makes it. Without them, the
// files it is made from may not be needed either.
func (m *minimizer) generatedHeaders() []candidate {
	tracked := map[string]bool{}
	for _, path := range m.paths {
		tracked[filepath.Base(path)] = true
	}
	includes := map[string][]span{}
	var order []string
	for _, path := range m.paths {
		f := m.files[path]
		if !isC(path) || f.keep || m.current.gone[path] {
			continue
		}
		for i, line := range f.lines {
			match := quotedIncludeRe.FindStringSubmatch(line)
			if match == nil || !m.alive(path, i) || tracked[filepath.Base(match[1])] {
				continue
			}
			if includes[match[1]] == nil {
				order = append(order, match[1])
			}
			includes[match[1]] = append(includes[match[1]], span{path: path, start: i, end: i + 1})
		}
	}
	var found []candidate
	for _, name := range order {
		found = append(found, candidate{spans: append(includes[name], m.mentions(name)...)})
	}
	return found
}

var harmlessRe = regexp.MustCompile(`^#\s*(?:include|if|ifdef|ifndef|else|elif|endif|pragma)\b`)

// dropUncompiled deletes the branches of #if that this build doesn't use. It
// returns the #if lines around the branches that it always uses.
func (m *minimizer) dropUncompiled(workers []*worker) []span {
	if m.expired() || m.runErr != nil {
		return nil
	}
	branches, wrappers := m.uncompiled(m.watch(true, false))
	if m.opts.Level == LevelDead {
		// Half an off switch is no use to a later run that could turn it on.
		branches, wrappers = m.sparingOffSwitches(branches), m.sparingOffSwitches(wrappers)
	}
	m.note("found %d branches that aren't compiled", len(branches))
	m.leftovers = append(m.leftovers, m.tryLearning(workers[0], branches, noNames)...)
	return wrappers
}

// dropUnused deletes what one watched run shows to be no use: the branches of #if
// that this build leaves out, the #if lines around those it always uses, and code
// that it compiles but never runs.
func (m *minimizer) dropUnused(workers []*worker) {
	if m.expired() || m.runErr != nil {
		return
	}
	seen := m.watch(true, true)
	branches, wrappers := m.uncompiled(seen)
	blocks, functions := m.unexecuted(seen)
	m.note("found %d branches that aren't compiled, %d #if lines that decide nothing, %d functions and %d blocks that never run",
		len(branches), len(wrappers), len(functions), len(blocks))
	// Code that isn't compiled doesn't need what it mentions.
	m.unseen = map[string]map[int]bool{}
	for _, sp := range branches {
		if m.unseen[sp.path] == nil {
			m.unseen[sp.path] = map[int]bool{}
		}
		for i := sp.start; i < sp.end; i++ {
			m.unseen[sp.path][i] = true
		}
	}
	// Empty functions rather than delete them: something may still mention them.
	// What only they used then goes too.
	var bodies []span
	for _, sp := range functions {
		if body, ok := m.body(sp); ok {
			bodies = append(bodies, body)
		}
	}
	bodies, blocks = m.withMatchingBrackets(bodies), m.withMatchingBrackets(blocks)
	// Later trials are quicker when the most is gone.
	sets := [][]span{append(branches, wrappers...), bodies}
	weigh := func(set []span) int {
		_, lines := m.apply(m.current, candidate{spans: set})
		return lines
	}
	if weigh(sets[1]) > weigh(sets[0]) {
		sets[0], sets[1] = sets[1], sets[0]
	}
	m.dropMost(workers, sets[0], noNames)
	m.dropMost(workers, sets[1], noNames)
	m.dropDead(workers)
	m.confirm()
	m.redo()
	if m.opts.Level != LevelFunctions {
		m.dropMost(workers, m.withoutNeededLabels(blocks), noNames)
		m.dropDead(workers)
	}
	m.dropStubs(workers, seen, functions)
	m.dropDead(workers)
	m.dropUnlinked(workers)
	m.dropIncludes(workers)
	m.dropDead(workers)
	m.dropRules(workers)
	m.confirm()
	m.redo()
}

// body returns what is between the braces of a function.
func (m *minimizer) body(sp span) (span, bool) {
	f := m.files[sp.path]
	if !isDefinition(f.infos[sp.start:sp.end]) {
		return span{}, false
	}
	last := sp.end - 1
	for last > sp.start && f.infos[last].code == "" {
		last--
	}
	for i := sp.start; i < last; i++ {
		if code := f.infos[i].code; !f.infos[i].directive && strings.Contains(code, "{") {
			ok := strings.HasSuffix(code, "{") && f.infos[last].code == "}" && i+1 < last
			return span{path: sp.path, start: i + 1, end: last}, ok
		}
	}
	return span{}, false
}

// dropUnlinked deletes functions and tables that the linker leaves out of every
// program the command builds.
func (m *minimizer) dropUnlinked(workers []*worker) {
	if m.expired() || m.runErr != nil {
		return
	}
	spans := m.unlinked()
	m.note("found %d definitions that aren't in the program", len(spans))
	if len(spans) == 0 {
		return
	}
	m.dropMost(workers, spans, m.definedIn)
	m.dropDead(workers)
}

// dropMost deletes all of spans but the few that turn out to be needed.
func (m *minimizer) dropMost(workers []*worker, spans []span, namesOf func(span) map[string]bool) {
	m.leftovers = append(m.leftovers, m.narrowDown(workers, m.tryLearning(workers[0], spans, namesOf), namesOf)...)
}

// narrowDown deletes what it can of spans, which can't all go, though no error
// says why. It splits them until what matters is found, which is worth doing at
// once if they are much code. It returns those that stayed.
func (m *minimizer) narrowDown(workers []*worker, spans []span, namesOf func(span) map[string]bool) (stayed []span) {
	if len(spans) < 2 {
		return spans
	}
	// Code that belongs together is usually needed together.
	sort.SliceStable(spans, func(i, j int) bool {
		if spans[i].path != spans[j].path {
			return spans[i].path < spans[j].path
		}
		return spans[i].start < spans[j].start
	})
	_, total := m.apply(m.current, candidate{spans: spans})
	smallest := max(12, total/100)
	narrow(m, workers, m.split(candidate{spans: spans}), func(c candidate) candidate { return c }, func(candidate) {},
		func(c candidate, output string) []candidate {
			if _, lines := m.apply(m.current, c); len(c.spans) == 1 || lines < smallest {
				stayed = append(stayed, c.spans...) // small, so these can wait
				return nil
			}
			next, _ := m.apply(m.current, c)
			if guilty, _ := m.newBlamer(next, c.spans, namesOf).blame(output); len(guilty) > 0 && len(guilty)*2 < len(c.spans) {
				rest := m.without(c.spans, guilty)
				for i := range guilty {
					stayed = append(stayed, c.spans[i])
				}
				if len(rest) > 0 {
					return []candidate{{spans: rest}}
				}
				return nil
			}
			return m.split(c)
		})
	if len(stayed) > 0 {
		var examples []string
		for _, sp := range stayed[:min(len(stayed), 12)] {
			line := sp.start
			for line < sp.end-1 && m.files[sp.path].infos != nil && m.files[sp.path].infos[line].code == "" {
				line++
			}
			examples = append(examples, fmt.Sprintf("%s:%d %.50s", sp.path, line+1, strings.TrimSpace(m.files[sp.path].lines[line])))
		}
		m.note("%d parts stayed, such as\n  %s", len(stayed), strings.Join(examples, "\n  "))
	}
	m.confirm()
	return stayed
}

// dropDead repeatedly removes everything that has become unreachable. Names that
// turn out to be needed go into m.learned, so that they aren't tried again.
func (m *minimizer) dropDead(workers []*worker) {
	w := workers[0]
	w.keepGoing = true
	defer func() { w.keepGoing = false }()
	learn := func(spans []span) {
		for _, sp := range spans {
			for name := range m.definedIn(sp) {
				m.learned[name] = true
			}
		}
	}
	for !m.expired() && m.runErr == nil {
		spans := m.deadUnits(m.learned)
		if len(spans) == 0 {
			return
		}
		if _, weight := m.apply(m.current, candidate{spans: spans}); weight == 0 {
			learn(spans) // each is tied to something that stays
			continue
		}
		ok, output := m.try(w, candidate{spans: spans})
		if ok {
			continue
		}
		m.explain(fmt.Sprintf("Removing %d unused definitions failed", len(spans)), output)
		// Also bring back whatever the needed code uses.
		for name := range quotedNames(output) {
			m.learned[name] = true
		}
		guilty, _ := m.newBlamer(w.state, spans, m.definedIn).in(w).blame(output)
		for i := range guilty {
			learn(spans[i : i+1])
		}
		if len(m.deadUnits(m.learned)) < len(spans) {
			continue
		}
		learn(m.narrowDown(workers, spans, m.definedIn))
	}
}

var systemIncludeRe = regexp.MustCompile(`^\s*#\s*include\s*<([^>]+)>`)

// isSystemInclude reports whether a line includes a header of the system, even if
// one of the project's files has the same name.
func isSystemInclude(line string) bool {
	match := systemIncludeRe.FindStringSubmatch(line)
	if match == nil {
		return false
	}
	_, err := os.Stat(filepath.Join("/usr/include", match[1]))
	return err == nil
}
