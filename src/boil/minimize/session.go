package minimize

import (
	"encoding/json"
	"fmt"
	"os"
	"os/exec"
	"os/signal"
	"path/filepath"
	"regexp"
	"runtime"
	"slices"
	"sort"
	"strings"
	"syscall"
	"time"
)

// This file is the interactive side, in the style of git bisect. Boil remembers
// the check command, works out which name would free the most code, and asks
// about it. The caller answers with Cut or Need.

type session struct {
	Command []string
	Keep    []string
	SameAs  string
	Needed  []string // names not to suggest again

	Expected  string            // what the command printed at SameAs, when last run
	CheckTime time.Duration     // how long a clean check takes
	Learned   []string          // names that look unused but are needed
	Used      map[string]string // how the compiler gets to see each file
}

func gitPath(name string) (root, path string, err error) {
	out, err := exec.Command("git", "rev-parse", "--show-toplevel", "--absolute-git-dir").Output()
	if err != nil {
		return "", "", fmt.Errorf("not in a git repository")
	}
	lines := strings.Split(strings.TrimSpace(string(out)), "\n")
	return lines[0], filepath.Join(lines[1], name), nil
}

func loadSession() (*session, error) {
	_, path, err := gitPath("boil-session.json")
	if err != nil {
		return nil, err
	}
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, fmt.Errorf("no session yet: run boil --minimize with your check command first")
	}
	s := &session{}
	return s, json.Unmarshal(data, s)
}

func (s *session) save() error {
	_, path, err := gitPath("boil-session.json")
	if err != nil {
		return err
	}
	data, err := json.Marshal(s)
	if err != nil {
		return err
	}
	return os.WriteFile(path, data, 0644)
}

// remember stores the settings of a --minimize run for later commands.
func remember(opts Options) (*session, error) {
	s, err := loadSession()
	if err != nil {
		s = &session{}
	}
	if s.SameAs != opts.SameAs || strings.Join(s.Command, "\x00") != strings.Join(opts.Command, "\x00") {
		s.Expected = ""
	}
	s.Command, s.Keep, s.SameAs = opts.Command, opts.Keep, opts.SameAs
	return s, s.save()
}

// resume loads the files as they are now, with the remembered settings.
func resume() (*minimizer, *session, error) {
	s, err := loadSession()
	if err != nil {
		return nil, nil, err
	}
	root, _, err := gitPath("")
	if err != nil {
		return nil, nil, err
	}
	m := &minimizer{
		opts:     Options{Command: s.Command, Keep: s.Keep, SameAs: s.SameAs, Level: LevelDead, Jobs: runtime.NumCPU()},
		root:     root,
		files:    map[string]*file{},
		deadline: time.Now().Add(5 * time.Minute),
		timeout:  2 * time.Minute,
		current:  &state{gone: map[string]bool{}, dead: map[string][]bool{}},
		failed:   map[string]bool{},
		learned:  map[string]bool{},
		started:  time.Now(),
	}
	for _, name := range s.Learned {
		m.learned[name] = true
	}
	m.confirmed, m.used = m.current, s.Used
	return m, s, m.load()
}

// Need records that names must stay, then suggests something else.
func Need(names []string) error {
	s, err := loadSession()
	if err != nil {
		return err
	}
	s.Needed = append(s.Needed, names...)
	if err := s.save(); err != nil {
		return err
	}
	return Suggest()
}

// Suggest prints the names whose removal would free the most code.
func Suggest() error {
	m, s, err := resume()
	if err != nil {
		return err
	}
	m.suggest(s)
	return nil
}

// Cut deletes names (or files), the statements that use them, and everything
// that only they needed, as far as the check still passes. Names that break it
// are set aside and the rest go ahead. It stops after limit.
func Cut(names []string, limit time.Duration) error {
	m, s, err := resume()
	if err != nil {
		return err
	}
	started := time.Now()
	m.deadline = started.Add(limit)
	step := func(format string, args ...any) {
		fmt.Printf("%4.0fs  %s\n", time.Since(started).Seconds(), fmt.Sprintf(format, args...))
	}
	cache, err := m.cacheDir()
	if err != nil {
		return err
	}
	if m.env, err = installShims(cache); err != nil {
		return err
	}
	defer m.saveOnSignal()()
	fresh := false // whether the original was run just now
	record := func() error {
		if err := m.recordExpected(); err != nil {
			return err
		}
		s.Expected, fresh = *m.expected, true
		return s.save()
	}
	if m.opts.SameAs != "" {
		if s.Expected == "" {
			if err := record(); err != nil {
				return err
			}
		}
		m.expected = &s.Expected
	}
	// Leave time for the clean checks at the end.
	m.deadline = m.deadline.Add(-min(2*s.CheckTime, limit/3))
	before, beforeFiles := m.size(m.current)
	w, err := m.newWorker(m.current)
	if err != nil {
		return err
	}
	defer w.close()

	attempt := func(names []string) (bool, string, candidate) {
		c, err := m.cutting(names)
		if err != nil {
			return false, err.Error(), c
		}
		ok, output, grown := m.tryGrowing(w, c)
		if !ok && !fresh && m.expected != nil && strings.Contains(output, differs) {
			// The check itself may have changed since the original was run.
			old := s.Expected
			if err := record(); err != nil {
				return false, err.Error(), c
			}
			if *m.expected != old {
				ok, output, grown = m.tryGrowing(w, c)
			}
		}
		return ok, output, grown
	}

	var unknown, done, late []string
	refused := map[string]string{}
	var known []string
	seen, used := map[string]bool{}, map[string]bool{}
	for _, path := range m.paths {
		if f := m.files[path]; f.lines != nil && !f.keep && !isDoc(path) && !isMakefile(path) {
			for i := range f.lines {
				for _, word := range f.wordsAt(i) {
					used[word] = true
				}
			}
		}
	}
	for _, name := range names {
		name = strings.TrimSpace(name)
		if name == "" || seen[name] {
			continue
		}
		seen[name] = true
		if f := m.files[filepath.Clean(name)]; f == nil && !used[name] {
			unknown = append(unknown, name)
			refused[name] = "  nothing here is called that"
		} else {
			known = append(known, name)
		}
	}
	// Deletes what only the names cut so far needed, and makes sure of it.
	tidy := func() {
		if len(m.pending) == 0 {
			return
		}
		m.dropDead([]*worker{w})
		m.dropUnlinked([]*worker{w})
		lines, _ := m.size(m.current)
		step("removed what only they needed: %d lines left", lines)
		m.confirm()
		step("checked with a clean build")
	}
	groups := [][]string{known}
	for len(groups) > 0 && m.runErr == nil {
		group := groups[0]
		groups = groups[1:]
		if len(group) == 0 {
			continue
		}
		if m.expired() {
			late = append(late, group...)
			continue
		}
		ok, output, c := attempt(group)
		switch {
		case ok:
			done = append(done, group...)
			lines, _ := m.size(m.current)
			step("cut %s: %d lines left", few(group), lines)
			if len(done) == len(group) {
				tidy() // the first group is the largest, so get that safe before going on
			}
		case m.expired():
			late = append(late, group...)
		case len(group) == 1:
			refused[group[0]] = summarize(output)
			step("cannot cut %s", group[0])
		default:
			bad := m.blame(w, c, output)
			var guilty, rest []string
			for _, name := range group {
				if bad[name] {
					guilty = append(guilty, name)
				} else {
					rest = append(rest, name)
				}
			}
			if len(guilty) == 0 || len(rest) == 0 {
				guilty, rest = group[len(group)/2:], group[:len(group)/2]
			}
			step("%d names together break the check; trying without %s", len(group), few(guilty))
			groups = append([][]string{rest}, append(groups, guilty)...)
		}
	}
	tidy()
	if m.runErr != nil {
		return m.runErr
	}
	for i, name := range names {
		if why := refused[strings.TrimSpace(name)]; why != "" && len(unknown) < len(names) {
			if i < 5 || len(refused) <= 5 {
				fmt.Printf("Could not cut %s:\n%s\n", name, why)
			} else {
				fmt.Printf("Could not cut %s\n", name)
			}
		}
	}
	if len(late) > 0 {
		fmt.Printf("Out of time for %s. Run --cut again with those, or allow more --time.\n", strings.Join(late, ","))
	}
	after, afterFiles := m.size(m.current)
	if after == before && afterFiles == beforeFiles {
		why := "nothing was changed"
		switch {
		case len(unknown) == len(names):
			why = "nothing here is called " + strings.Join(names, ", ") + ". Nothing was changed"
		case len(done) > 0:
			why = "it only passed with leftovers from an earlier build, or with other compiler flags. Nothing was changed"
		}
		return fmt.Errorf("%s", why)
	}
	if err := m.writeBack(); err != nil {
		return err
	}
	fmt.Printf("Cut %s: %d lines and %d files gone, %d lines in %d files left.\n",
		few(done), before-after, beforeFiles-afterFiles, after, afterFiles)
	s.Learned = nil
	for name := range m.learned {
		s.Learned = append(s.Learned, name)
	}
	sort.Strings(s.Learned)
	if err := s.save(); err != nil {
		return err
	}
	m, s, err = resume()
	if err != nil {
		return err
	}
	m.suggest(s)
	return nil
}

// few shortens a list of names for printing.
func few(names []string) string {
	if len(names) <= 6 {
		return strings.Join(names, ", ")
	}
	return fmt.Sprintf("%s and %d more", strings.Join(names[:5], ", "), len(names)-5)
}

// saveOnSignal keeps the confirmed deletions if boil is interrupted, for
// instance by a caller's own time limit. The result turns it off again.
func (m *minimizer) saveOnSignal() func() {
	signals := make(chan os.Signal, 1)
	signal.Notify(signals, syscall.SIGINT, syscall.SIGTERM, syscall.SIGHUP)
	go func() {
		if _, ok := <-signals; !ok {
			return
		}
		m.mu.Lock() // held until exit, so that nothing else changes
		err := m.writeBack()
		for _, dir := range m.scratch {
			os.RemoveAll(dir)
		}
		lines, files := m.size(m.confirmed)
		fmt.Printf("Interrupted. Kept what was already checked: %d lines in %d files left.\n", lines, files)
		if err != nil {
			fmt.Fprintln(os.Stderr, err)
		}
		os.Exit(1)
	}()
	return func() { signal.Stop(signals); close(signals) }
}

// blame works out which requested names the errors come from.
func (m *minimizer) blame(w *worker, c candidate, output string) map[string]bool {
	accused := map[string]bool{}
	guilty, _ := m.newBlamer(w.state, c.spans, m.definedWithin).in(w).blame(output)
	for i := range guilty {
		for _, name := range c.spans[i].causes {
			accused[name] = true
		}
	}
	return accused
}

const differs = "the output differs from the original"

var importantRe = regexp.MustCompile(`error|undefined reference|No rule|differ|[Ee]xpected|FAIL`)

// summarize picks the useful lines out of a failure.
func summarize(output string) string {
	if at := strings.Index(output, differs); at >= 0 {
		return output[at:min(len(output), at+700)]
	}
	var lines []string
	seen := map[string]bool{}
	for _, line := range strings.Split(output, "\n") {
		if importantRe.MatchString(line) && !seen[line] {
			seen[line] = true
			if len(line) > 200 {
				line = line[:200]
			}
			lines = append(lines, "  "+line)
		}
	}
	if len(lines) == 0 {
		return tail(output, 800)
	}
	if len(lines) > 8 {
		lines = append(lines[:8], fmt.Sprintf("  ... and %d more", len(lines)-8))
	}
	return strings.Join(lines, "\n")
}

func (m *minimizer) alive(path string, i int) bool {
	dead := m.current.dead[path]
	return !m.current.gone[path] && (dead == nil || !dead[i])
}

// code is a line without comments and strings where boil knows the language.
func (f *file) code(path string, i int) string {
	if isC(path) {
		return f.infos[i].code
	}
	return f.lines[i]
}

// wordsAt returns the names on a line, without comments and strings where boil
// knows the language.
func (f *file) wordsAt(i int) []string {
	if f.words == nil {
		f.words = make([][]string, len(f.lines))
		for i := range f.lines {
			f.words[i] = wordRe.FindAllString(f.code(f.path, i), -1)
		}
	}
	return f.words[i]
}

var notTypes = map[string]bool{"return": true, "goto": true, "case": true, "else": true, "sizeof": true, "do": true, "struct": true, "enum": true, "union": true}

// namesAt returns the words on a line that can mention something, which leaves out
// the members in a.member and a->member.
func (f *file) namesAt(i int) []string {
	code := f.code(f.path, i)
	if !strings.Contains(code, ".") && !strings.Contains(code, "->") {
		return f.wordsAt(i)
	}
	var names []string
	for _, at := range wordRe.FindAllStringIndex(code, -1) {
		before := strings.TrimRight(code[:at[0]], " \t")
		if strings.HasSuffix(before, "->") || (strings.HasSuffix(before, ".") && !strings.HasSuffix(before, "...")) {
			continue
		}
		names = append(names, code[at[0]:at[1]])
	}
	return names
}

var calledRe = regexp.MustCompile(`^[^={]*\w\s*\(\s*[^*\s]`)

// kindOf says what a unit is: 'm' for a macro, 's' for a struct or union, 'f' for a
// function or its declaration, or 0.
func (f *file) kindOf(u *unit) byte {
	code := ""
	for i := u.start; i < u.end && len(code) < 1000; i++ {
		if info := f.infos[i]; info.code != "" {
			if code == "" && info.directive {
				return 'm'
			}
			if !info.directive {
				code += info.code + " "
			}
		}
	}
	switch {
	case structRe.MatchString(code) && !strings.Contains(outsideBraces(code), "=") && !strings.Contains(outsideBraces(code), "("):
		return 's'
	case strings.HasPrefix(code, "typedef"):
		return 0
	case calledRe.MatchString(code):
		return 'f'
	}
	return 0
}

var structRe = regexp.MustCompile(`^(?:typedef\s+)?(?:struct|union)\s+\w*\s*\{`)

// isLocal reports whether name on line i is a parameter or a variable of the
// function around it, which only happens to share the name.
func (f *file) isLocal(i int, name string) bool {
	if !isC(f.path) {
		return false
	}
	for _, u := range f.units {
		if i < u.start || i >= u.end {
			continue
		}
		if len(u.children) == 0 || slices.Contains(u.names, name) || !isDefinition(f.infos[u.start:u.end]) {
			return false
		}
		declared := regexp.MustCompile(`(?:(\w+)(?:\s+|\s*\*[\s*]*)|^\*+\s*)` + name + `\s*(?:=[^=]|[;,\[)])`)
		for j := u.start; j < u.end; j++ {
			if !slices.Contains(f.wordsAt(j), name) {
				continue
			}
			match := declared.FindStringSubmatch(f.infos[j].code)
			if match == nil || notTypes[match[1]] {
				continue
			}
			if match[1] != "" || (j > u.start && strings.HasSuffix(f.infos[j-1].code, ",")) {
				return true
			}
		}
		return false
	}
	return false
}

func isDoc(path string) bool {
	switch filepath.Ext(path) {
	case ".md", ".txt", ".log", ".json", ".html", ".adoc", ".asciidoc", ".rst", ".texi", ".texinfo", ".po", ".pot":
		return true
	}
	return false
}

// cutting finds what to delete to be rid of names.
func (m *minimizer) cutting(names []string) (candidate, error) {
	var c candidate
	wanted := map[string][]string{} // names to delete, and the requests they come from
	for _, name := range names {
		path := filepath.Clean(name)
		if f := m.files[path]; f != nil {
			if f.keep {
				return c, fmt.Errorf("%s is marked to be kept", path)
			}
			for _, sp := range m.wholeFile(path).spans {
				sp.causes = []string{name}
				c.spans = append(c.spans, sp)
			}
			if filepath.Ext(path) != ".h" {
				for _, u := range f.units {
					if u.end-u.start > 1 && len(u.names) > 0 && !m.definedElsewhere(u.names[len(u.names)-1], path) {
						wanted[u.names[len(u.names)-1]] = []string{name}
					}
				}
			}
			continue
		}
		wanted[name] = []string{name}
	}
	found := m.mentionsOf(wanted)
	if len(found)+len(c.spans) == 0 {
		return c, fmt.Errorf("nothing here is called %s", strings.Join(names, ", "))
	}
	c.spans = append(c.spans, found...)
	return c, nil
}

// definedElsewhere reports whether another .c file has its own definition.
func (m *minimizer) definedElsewhere(name, path string) bool {
	for _, other := range m.paths {
		if other == path || !isC(other) || filepath.Ext(other) == ".h" || m.current.gone[other] {
			continue
		}
		for _, u := range m.files[other].units {
			if u.end-u.start > 3 {
				for _, n := range u.names {
					if n == name && m.alive(other, u.start) {
						return true
					}
				}
			}
		}
	}
	return false
}

// mentionsOf returns the definitions of names, and the smallest statement around
// each use of them. Each span gets the causes of the names found in it.
func (m *minimizer) mentionsOf(names map[string][]string) []span {
	var spans []span
	if len(names) == 0 {
		return nil
	}
	for _, path := range m.paths {
		f := m.files[path]
		if f.keep || f.lines == nil || m.current.gone[path] || isDoc(path) || isMakefile(path) {
			continue
		}
		last := span{}
		for i := range f.lines {
			if !m.alive(path, i) {
				continue
			}
			var causes []string
			for _, word := range f.wordsAt(i) {
				if found := names[word]; found != nil && !f.isLocal(i, word) {
					causes = append(causes, found...)
				}
			}
			if len(causes) == 0 {
				continue
			}
			sp := span{path: path, start: i, end: i + 1}
			for units := f.units; ; {
				var inside *unit
				for _, u := range units {
					if u.start <= i && i < u.end {
						inside = u
					}
				}
				if inside == nil {
					break
				}
				sp = m.unitSpan(path, inside)
				units = inside.children
			}
			if sp.start != last.start || sp.end != last.end || last.path == "" {
				spans = append(spans, sp)
				last = sp
			}
			merged := &spans[len(spans)-1]
			merged.causes = append(merged.causes, causes...)
		}
	}
	return spans
}

// tryGrowing deletes c. While the build complains about names that c defined,
// it also deletes the uses of those names. It returns what it ended up trying.
func (m *minimizer) tryGrowing(w *worker, c candidate) (bool, string, candidate) {
	output := ""
	for round := 0; round < 12 && !m.expired(); round++ {
		var ok bool
		started := time.Now()
		ok, output = m.try(w, c)
		if os.Getenv("BOIL_VERBOSE") != "" {
			fmt.Printf("Attempt %d: %d parts, %v, %.1fs\n%s\n", round+1, len(c.spans), ok, time.Since(started).Seconds(), summarize(output))
		}
		if ok || m.runErr != nil {
			return ok, output, c
		}
		quoted := quotedNames(output)
		missing := map[string][]string{}
		for _, sp := range c.spans {
			for name := range m.definedWithin(sp) {
				if quoted[name] {
					missing[name] = append(missing[name], sp.causes...)
				}
			}
		}
		size := func(c candidate) int { _, weight := m.apply(m.current, c); return weight }
		more := m.mentionsOf(missing)
		if strings.Contains(output, "without a previous") {
			more = append(more, m.danglingElse(c.spans)...)
		}
		grown := candidate{spans: append(append([]span{}, c.spans...), more...)}
		if size(grown) == size(c) {
			return false, output, c
		}
		c = grown
	}
	return false, output, c
}

var elseRe = regexp.MustCompile(`^\s*else\b`)

// danglingElse returns the else branches that follow a deleted if.
func (m *minimizer) danglingElse(spans []span) []span {
	var found []span
	for _, sp := range spans {
		f := m.files[sp.path]
		var visit func(units []*unit)
		visit = func(units []*unit) {
			for i, u := range units {
				if u.start != sp.start || u.end != sp.end {
					if u.start <= sp.start && sp.end <= u.end {
						visit(u.children)
					}
					continue
				}
				for _, next := range units[i+1:] {
					first := next.start
					for first < next.end-1 && (!m.alive(sp.path, first) || strings.TrimSpace(f.infos[first].code) == "") {
						first++
					}
					if !elseRe.MatchString(f.infos[first].code) {
						break
					}
					part := m.unitSpan(sp.path, next)
					part.causes = sp.causes
					found = append(found, part)
				}
				return
			}
		}
		if !elseRe.MatchString(f.infos[sp.start].code) {
			visit(f.units)
		}
	}
	return found
}

// definedWithin returns the names of all units inside sp.
func (m *minimizer) definedWithin(sp span) map[string]bool {
	names := map[string]bool{}
	for _, u := range m.files[sp.path].units {
		if u.start >= sp.start && u.end <= sp.end {
			for _, name := range u.names {
				names[name] = true
			}
		}
	}
	return names
}

type use struct {
	path string
	line int // as numbered in the file now
}

type suggestion struct {
	name    string
	lines   int
	defined string
	uses    []use
}

// suggestions ranks names by how much code can only be reached through them:
// the code they dominate in the graph of what mentions what.
func (m *minimizer) suggestions() (found []suggestion, total int) {
	type node struct {
		name   string // set for names, empty for units
		path   string
		weight int
		next   []int
	}
	nodes := []node{{}} // 0 is the root: everything kept for sure
	byName := map[string]int{}
	uses := map[string][]use{}
	defined := map[string]string{}
	for _, path := range m.paths {
		f := m.files[path]
		if !isC(path) || f.lines == nil || m.current.gone[path] {
			continue
		}
		for _, u := range f.units {
			for _, name := range u.names {
				if byName[name] == 0 {
					byName[name] = len(nodes)
					nodes = append(nodes, node{name: name})
				}
			}
		}
	}
	link := func(from int, words []string, own map[string]bool, where use) {
		for _, word := range words {
			if id := byName[word]; id != 0 && !own[word] {
				nodes[from].next = append(nodes[from].next, id)
				if known := uses[word]; len(known) == 0 || known[len(known)-1] != where {
					uses[word] = append(known, where)
				}
			}
		}
	}
	for _, path := range m.paths {
		f := m.files[path]
		if f.lines == nil || m.current.gone[path] || (isDoc(path) && !f.keep) {
			continue
		}
		number := make([]int, len(f.lines))
		n := 0
		for i := range f.lines {
			if m.alive(path, i) {
				if !isMakefile(path) || strings.HasSuffix(f.lines[i], "\n") {
					n++
				}
				total += f.weight[i]
			}
			number[i] = n
		}
		if isMakefile(path) {
			continue // its words are files and settings, not names in the code
		}
		if !isC(path) || f.keep {
			for i := range f.lines {
				if m.alive(path, i) {
					link(0, f.wordsAt(i), nil, use{path, number[i]})
				}
			}
			continue
		}
		for _, u := range f.units {
			from, own := 0, map[string]bool{}
			weight := 0
			for i := u.start; i < u.end; i++ {
				if m.alive(path, i) {
					weight += f.weight[i]
				}
			}
			if len(u.names) > 0 {
				from = len(nodes)
				nodes = append(nodes, node{path: path, weight: weight})
				for _, name := range u.names {
					own[name] = true
					nodes[byName[name]].next = append(nodes[byName[name]].next, from)
					if weight > 3 && filepath.Ext(path) != ".h" || defined[name] == "" {
						defined[name] = path
					}
				}
			}
			for i := u.start; i < u.end; i++ {
				if m.alive(path, i) {
					link(from, f.wordsAt(i), own, use{path, number[i]})
				}
			}
		}
	}
	if id := byName["main"]; id != 0 {
		nodes[0].next = append(nodes[0].next, id)
	}

	// Dominators, by Cooper, Harvey and Kennedy's algorithm.
	order := make([]int, 0, len(nodes)) // postorder
	position := make([]int, len(nodes))
	visited := make([]bool, len(nodes))
	type frame struct{ id, child int }
	stack := []frame{{}}
	visited[0] = true
	for len(stack) > 0 {
		top := &stack[len(stack)-1]
		if top.child < len(nodes[top.id].next) {
			child := nodes[top.id].next[top.child]
			top.child++
			if !visited[child] {
				visited[child] = true
				stack = append(stack, frame{id: child})
			}
			continue
		}
		position[top.id] = len(order)
		order = append(order, top.id)
		stack = stack[:len(stack)-1]
	}
	previous := make([][]int, len(nodes))
	for id := range nodes {
		if visited[id] {
			for _, child := range nodes[id].next {
				previous[child] = append(previous[child], id)
			}
		}
	}
	dominator := make([]int, len(nodes))
	for i := range dominator {
		dominator[i] = -1
	}
	dominator[0] = 0
	for changed := true; changed; {
		changed = false
		for i := len(order) - 2; i >= 0; i-- {
			id, best := order[i], -1
			for _, p := range previous[id] {
				if dominator[p] < 0 {
					continue
				}
				if best < 0 {
					best = p
					continue
				}
				a, b := p, best
				for a != b {
					for position[a] < position[b] {
						a = dominator[a]
					}
					for position[b] < position[a] {
						b = dominator[b]
					}
				}
				best = a
			}
			if best != dominator[id] {
				dominator[id] = best
				changed = true
			}
		}
	}
	frees := make([]int, len(nodes))
	for _, id := range order { // children come before their dominators
		frees[id] += nodes[id].weight
		if id != 0 {
			frees[dominator[id]] += frees[id]
		}
	}

	ranked := append([]int{}, order...)
	sort.SliceStable(ranked, func(i, j int) bool { return frees[ranked[i]] > frees[ranked[j]] })
	shown := map[int]bool{}
	for _, id := range ranked {
		name := nodes[id].name
		if name == "" || name == "main" || frees[id] < 25 || frees[id]*5 > total*2 {
			continue // too small to matter, or most of the program
		}
		nested := false
		for up := dominator[id]; up != 0; up = dominator[up] {
			nested = nested || (shown[up] && frees[id]*10 > frees[up]*7)
		}
		if nested {
			continue // nearly the same cut as one already listed
		}
		shown[id] = true
		found = append(found, suggestion{name: name, lines: frees[id], defined: defined[name], uses: uses[name]})
	}
	return found, total
}

// suggest prints where the code is and the best cuts.
func (m *minimizer) suggest(s *session) {
	found, total := m.suggestions()
	needed := map[string]bool{}
	for _, name := range s.Needed {
		needed[name] = true
	}
	type size struct {
		path  string
		lines int
	}
	var sizes []size
	for _, path := range m.paths {
		n := 0
		for i := range m.files[path].lines {
			if m.alive(path, i) {
				n += m.files[path].weight[i]
			}
		}
		if n > 0 && !m.files[path].keep {
			sizes = append(sizes, size{path, n})
		}
	}
	sort.SliceStable(sizes, func(i, j int) bool { return sizes[i].lines > sizes[j].lines })
	var largest []string
	for _, sz := range sizes[:min(8, len(sizes))] {
		largest = append(largest, fmt.Sprintf("%s %d", sz.path, sz.lines))
	}
	fmt.Printf("Largest files: %s\n", strings.Join(largest, ", "))
	var rows []string
	for _, sg := range found {
		if needed[sg.name] || len(rows) == 12 {
			continue
		}
		var places []string
		for _, u := range sg.uses {
			if u.path != sg.defined || len(sg.uses) <= 3 {
				places = append(places, fmt.Sprintf("%s:%d", u.path, u.line))
			}
		}
		more := ""
		if len(places) > 3 {
			more = fmt.Sprintf(" +%d", len(places)-3)
			places = places[:3]
		}
		rows = append(rows, fmt.Sprintf("  %6d  %-28s %s, used at %s%s", sg.lines, sg.name, sg.defined, strings.Join(places, " "), more))
	}
	if len(rows) == 0 {
		return
	}
	fmt.Printf("Lines freed by cutting one name (of %d):\n%s\n", total, strings.Join(rows, "\n"))
	fmt.Println("Which of these do you not need? boil --cut NAME,... deletes them with their uses and checks the result.\n" +
		"boil --need NAME,... stops suggesting them.")
}
