package minimize

import (
	"encoding/json"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"runtime"
	"sort"
	"strings"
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

	Expected string // what the command printed at SameAs, when last run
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
func remember(opts Options) error {
	s, err := loadSession()
	if err != nil {
		s = &session{}
	}
	s.Command, s.Keep, s.SameAs = opts.Command, opts.Keep, opts.SameAs
	s.Expected = ""
	return s.save()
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
	}
	m.confirmed = m.current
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
// that only they needed. Nothing changes unless the check still passes.
func Cut(names []string) error {
	m, s, err := resume()
	if err != nil {
		return err
	}
	started := time.Now()
	step := func(name string) {
		if os.Getenv("BOIL_VERBOSE") != "" {
			fmt.Printf("%s: %.1fs so far\n", name, time.Since(started).Seconds())
		}
	}
	cache, err := m.cacheDir()
	if err != nil {
		return err
	}
	if m.env, err = installShims(cache); err != nil {
		return err
	}
	fresh := s.Expected == "" // whether the original was run just now
	record := func() error {
		if err := m.recordExpected(); err != nil {
			return err
		}
		s.Expected, fresh = *m.expected, true
		return s.save()
	}
	if m.opts.SameAs != "" {
		if fresh {
			if err := record(); err != nil {
				return err
			}
		}
		m.expected = &s.Expected
	}
	step("expected output")
	before, beforeFiles := m.size(m.current)
	w, err := m.newWorker(m.current)
	if err != nil {
		return err
	}
	defer w.close()

	// What already looks unused was tried by earlier runs and turned out to matter.
	known := map[string]bool{}
	for _, sp := range m.deadUnits(nil) {
		for name := range m.definedIn(sp) {
			known[name] = true
		}
	}
	attempt := func(names []string) (bool, string) {
		c, err := m.cutting(names)
		if err != nil {
			return false, err.Error()
		}
		ok, output := m.tryGrowing(w, c)
		if !ok && !fresh && m.expected != nil && strings.Contains(output, differs) {
			// The check itself may have changed since the original was run.
			old := s.Expected
			if err := record(); err != nil {
				return false, err.Error()
			}
			if *m.expected != old {
				ok, output = m.tryGrowing(w, c)
			}
		}
		return ok, output
	}
	var done []string
	ok, output := attempt(names)
	if ok {
		done = names
	} else if len(names) > 1 {
		for _, name := range names {
			if m.expired() || m.runErr != nil {
				fmt.Printf("%s: not tried, out of time\n", name)
			} else if one, why := attempt([]string{name}); one {
				ok = true
				done = append(done, name)
			} else {
				fmt.Printf("Could not cut %s:\n%s\n", name, summarize(why))
			}
		}
		if !ok {
			return fmt.Errorf("nothing was changed")
		}
	}
	step("cut")
	if ok {
		m.dropDead([]*worker{w}, known)
		step("unused code")
		m.confirm()
		step("clean check")
	}
	if m.runErr != nil {
		return m.runErr
	}
	after, afterFiles := m.size(m.current)
	if after == before && afterFiles == beforeFiles {
		if ok {
			output = "it only passed with leftovers from an earlier build, or with other compiler flags"
		}
		return fmt.Errorf("could not cut %s. Nothing was changed. The check said:\n%s",
			strings.Join(names, ", "), summarize(output))
	}
	if err := m.writeBack(); err != nil {
		return err
	}
	fmt.Printf("Cut %s: %d lines and %d files gone, %d lines in %d files left.\n",
		strings.Join(done, ", "), before-after, beforeFiles-afterFiles, after, afterFiles)
	m, s, err = resume()
	if err != nil {
		return err
	}
	m.suggest(s)
	return nil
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

func isDoc(path string) bool {
	switch filepath.Ext(path) {
	case ".md", ".txt", ".log", ".json", ".html":
		return true
	}
	return false
}

// cutting finds what to delete to be rid of names.
func (m *minimizer) cutting(names []string) (candidate, error) {
	var c candidate
	wanted := map[string]bool{}
	for _, name := range names {
		path := filepath.Clean(name)
		if f := m.files[path]; f != nil {
			if f.keep {
				return c, fmt.Errorf("%s is marked to be kept", path)
			}
			c.spans = append(c.spans, m.wholeFile(path).spans...)
			if filepath.Ext(path) != ".h" {
				for _, u := range f.units {
					if u.end-u.start > 1 && len(u.names) > 0 && !m.definedElsewhere(u.names[len(u.names)-1], path) {
						wanted[u.names[len(u.names)-1]] = true
					}
				}
			}
			continue
		}
		wanted[name] = true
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
// each use of them.
func (m *minimizer) mentionsOf(names map[string]bool) []span {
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
			hit := false
			for _, word := range wordRe.FindAllString(f.code(path, i), -1) {
				hit = hit || names[word]
			}
			if !hit {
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
		}
	}
	return spans
}

// tryGrowing deletes c. While the build complains about names that c defined,
// it also deletes the uses of those names.
func (m *minimizer) tryGrowing(w *worker, c candidate) (bool, string) {
	output := ""
	for round := 0; round < 12 && !m.expired(); round++ {
		var ok bool
		started := time.Now()
		ok, output = m.try(w, c)
		if os.Getenv("BOIL_VERBOSE") != "" {
			fmt.Printf("Attempt %d: %d parts, %v, %.1fs\n%s\n", round+1, len(c.spans), ok, time.Since(started).Seconds(), summarize(output))
		}
		if ok || m.runErr != nil {
			return ok, output
		}
		defined := map[string]bool{}
		for _, sp := range c.spans {
			for name := range m.definedWithin(sp) {
				defined[name] = true
			}
		}
		missing := map[string]bool{}
		for _, quoted := range quotedRe.FindAllString(output, -1) {
			for _, name := range wordRe.FindAllString(quoted, -1) {
				if defined[name] {
					missing[name] = true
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
			return false, output
		}
		c = grown
	}
	return false, output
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
					found = append(found, m.unitSpan(sp.path, next))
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
	link := func(from int, text string, own map[string]bool, where use) {
		for _, word := range wordRe.FindAllString(text, -1) {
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
					link(0, f.lines[i], nil, use{path, number[i]})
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
					link(from, f.infos[i].code, own, use{path, number[i]})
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
