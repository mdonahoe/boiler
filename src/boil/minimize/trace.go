package minimize

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io/fs"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"runtime"
	"sort"
	"strconv"
	"strings"
	"sync"
)

// This file finds C code that the build or the command never uses, by watching
// one run: lines the preprocessor drops, and lines that never execute. Each kind
// is then deleted in bulk and checked like any other deletion.

const (
	traceEnv = "BOIL_CC_TRACE" // directory to record compiled lines in
	coverEnv = "BOIL_CC_COVER" // compile for coverage

	symbolsEnv = "BOIL_CC_SYMBOLS" // directory to list each program's symbols in
)

var markerRe = regexp.MustCompile(`^# (\d+) "((?:[^"\\]|\\.)*)"((?: \d)*)`)

// traceCompile records which source lines the preprocessor lets through.
func traceCompile(dir, compiler string, flags []string, source string) {
	out, err := exec.Command(compiler, append(append([]string{}, flags...), "-E", "-dD", source)...).Output()
	if err != nil {
		return
	}
	// A file with nothing in it for the compiler counts too.
	active := map[string]map[int]bool{source: {}}
	file, line := "", 0
	mark := func(n int) {
		if active[file] == nil {
			active[file] = map[int]bool{}
		}
		active[file][n] = true
	}
	for _, text := range strings.Split(string(out), "\n") {
		if m := markerRe.FindStringSubmatch(text); m != nil {
			line, _ = strconv.Atoi(m[1])
			file = m[2]
			if active[file] == nil {
				active[file] = map[int]bool{}
			}
			if strings.Contains(m[3], " 2") {
				mark(line - 1) // back from an #include on the line before
			}
			continue
		}
		if strings.TrimSpace(text) != "" {
			mark(line)
		}
		line++
	}
	result := map[string][]int{}
	for name, lines := range active {
		if strings.HasPrefix(name, "<") || strings.HasPrefix(name, "/usr/") {
			continue
		}
		full, err := filepath.Abs(name)
		if err != nil {
			continue
		}
		if result[full] == nil {
			result[full] = []int{}
		}
		for n := range lines {
			result[full] = append(result[full], n)
		}
		sort.Ints(result[full])
	}
	if data, err := json.Marshal(result); err == nil {
		if f, err := os.CreateTemp(dir, "trace_"); err == nil {
			f.Write(data)
			f.Close()
		}
	}
}

// observe runs the command in a clean copy with an extra setting for the
// compiler stand-ins, then hands the copy's directory to collect.
func (m *minimizer) observe(collect func(dir string), settings ...string) bool {
	w, err := m.newWorker(m.current)
	if err != nil {
		return false
	}
	defer w.close()
	w.extraEnv = settings
	w.patient = true
	if ok, output := w.runOutput(); !ok {
		if !m.expired() {
			what := map[string]string{traceEnv: "the preprocessor", coverEnv: "coverage", symbolsEnv: "the linker"}
			var asked []string
			for _, setting := range settings {
				name, _, _ := strings.Cut(setting, "=")
				asked = append(asked, what[name])
			}
			fmt.Printf("Warning: the build that asks %s what is unused failed, so that step was skipped:\n%s\n", strings.Join(asked, " and "), summarize(output))
		}
		return false
	}
	dir, err := filepath.EvalSymlinks(w.dir)
	if err != nil {
		dir = w.dir
	}
	collect(dir)
	return true
}

// liveLines maps the line numbers of a file's current text to original indexes.
func (m *minimizer) liveLines(path string) []int { return m.liveIn(m.current, path) }

func (m *minimizer) liveIn(s *state, path string) []int {
	var index []int
	dead := s.dead[path]
	for i := range m.files[path].lines {
		if dead == nil || !dead[i] {
			index = append(index, i)
		}
	}
	return index
}

// lineSets turns line numbers in the current text, or in a file made from it,
// into original line indexes.
func (m *minimizer) lineSets(dir string, seen map[string]map[int]bool) map[string]map[int]bool {
	result := map[string]map[int]bool{}
	add := func(path string, i int) {
		if result[path] == nil {
			result[path] = map[int]bool{}
		}
		result[path][i] = true
	}
	var from *origins
	for full, numbers := range seen {
		path, err := filepath.Rel(dir, full)
		if err != nil {
			continue
		}
		f := m.files[path]
		if f == nil {
			if from == nil {
				from = m.newOrigins(m.current)
			}
			for n, at := range from.of(full) {
				if numbers[n+1] && at.path != "" && !m.files[at.path].keep {
					add(at.path, at.line)
				}
			}
			continue
		}
		if !f.holdsC() || f.keep {
			continue
		}
		if result[path] == nil {
			result[path] = map[int]bool{}
		}
		index := m.liveLines(path)
		for n := range numbers {
			if n >= 1 && n <= len(index) {
				add(path, index[n-1])
			}
		}
	}
	return result
}

// directiveEnd returns the line after the directive at i, which may continue
// over several lines.
func (f *file) directiveEnd(i int) int {
	for i < len(f.lines)-1 && strings.HasSuffix(strings.TrimRight(f.lines[i], " \t\r\n"), "\\") {
		i++
	}
	return i + 1
}

var lineDirectiveRe = regexp.MustCompile(`^#\s*(?:line\b|\d)`)

// sight is what one watched run did with each line: whether it was compiled,
// whether it could run, and whether it did.
type sight struct {
	compiled, known, ran map[string]map[int]bool
	each                 []map[string][]int // the line numbers that each compile saw, in order
}

// watch builds and runs the command once to see what it uses.
func (m *minimizer) watch(compiled, ran bool) (s sight) {
	trace, err := os.MkdirTemp("", "boil_trace_")
	if err != nil {
		return s
	}
	defer os.RemoveAll(trace)
	collect := func(dir string) {
		if compiled {
			s.compiled = m.lineSets(dir, readTrace(trace))
			for _, one := range readTraces(trace) {
				own := map[string][]int{}
				for full, numbers := range one {
					if path, err := filepath.Rel(dir, full); err == nil && m.files[path] != nil {
						own[path] = numbers
					}
				}
				s.each = append(s.each, own)
			}
		}
		if ran {
			known, seen := readCoverage(dir)
			s.known, s.ran = m.lineSets(dir, known), m.lineSets(dir, seen)
		}
	}
	var settings []string
	if compiled {
		settings = append(settings, traceEnv+"="+trace)
	}
	if ran {
		settings = append(settings, coverEnv+"=1")
	}
	if !m.observe(collect, settings...) && compiled && ran && !m.expired() {
		// Either one may still work without the other.
		return m.watch(true, false)
	}
	return s
}

// readTraces reads what traceCompile wrote for each compile.
func readTraces(trace string) (all []map[string][]int) {
	entries, _ := os.ReadDir(trace)
	for _, entry := range entries {
		data, _ := os.ReadFile(filepath.Join(trace, entry.Name()))
		var found map[string][]int
		if json.Unmarshal(data, &found) == nil {
			all = append(all, found)
		}
	}
	return all
}

// readTrace puts together what all compiles saw.
func readTrace(trace string) map[string]map[int]bool {
	seen := map[string]map[int]bool{}
	for _, found := range readTraces(trace) {
		for name, lines := range found {
			if seen[name] == nil {
				seen[name] = map[int]bool{}
			}
			for _, n := range lines {
				seen[name][n] = true
			}
		}
	}
	return seen
}

// sometimesOff returns a function that reports whether any compile saw the file
// but not the lines from one index up to another. A compile doesn't count if it
// left out everything between outer and its end, where those lines are.
func (m *minimizer) sometimesOff(path string, seen sight) func(from, to, outer, end int) bool {
	var views [][]int
	for _, one := range seen.each {
		if lines, ok := one[path]; ok {
			views = append(views, lines)
		}
	}
	index := m.liveLines(path)
	return func(from, to, outer, end int) bool {
		number := func(i int) int { return sort.SearchInts(index, i) + 1 }
		has := func(lines []int, a, b int) bool {
			at := sort.SearchInts(lines, number(a))
			return at < len(lines) && lines[at] < number(b)
		}
		for _, lines := range views {
			if !has(lines, from, to) && has(lines, outer, end) {
				return true
			}
		}
		return false
	}
}

// uncompiled returns two sets of deletions: branches of #if that were never
// compiled, and the #if lines around branches that always were.
func (m *minimizer) uncompiled(seen sight) (branches, wrappers []span) {
	for path, active := range seen.compiled {
		f := m.files[path]
		dead := m.current.dead[path]
		alive := func(i int) bool { return dead == nil || !dead[i] }
		generated := false
		for _, info := range f.infos {
			generated = generated || (info.directive && lineDirectiveRe.MatchString(info.code))
		}
		// Some lines of a file that is copied into another can't be told apart.
		sure := m.used == nil || m.used[path] == usedItself
		if generated || (len(active) == 0 && !sure) {
			continue // #line makes the compiler report some other file's lines
		}
		off := m.sometimesOff(path, seen)
		groups := conditionalGroups(f.infos)
		for _, group := range groups {
			if !alive(group[0]) {
				continue
			}
			var inner []span
			live, unclear := 0, false
			liveFrom, liveTo := 0, 0
			for b := 0; b+1 < len(group); b++ {
				used := false
				for i := f.directiveEnd(group[b]); i < group[b+1]; i++ {
					used = used || (active[i] && alive(i))
				}
				if !sure && !used && group[b+1]-group[b] < 8 {
					unclear = true // it is too short to be found in the copy
					continue
				}
				if used {
					live++
					liveFrom, liveTo = f.directiveEnd(group[b]), group[b+1]
					continue
				}
				start := f.directiveEnd(group[b])
				if b > 0 && b+2 == len(group) {
					start = group[b] // the last #else can go with its contents
				}
				inner = append(inner, span{path: path, start: start, end: group[b+1]})
			}
			last := group[len(group)-1]
			if live == 0 {
				if !sure {
					continue
				}
				branches = append(branches, span{path: path, start: group[0], end: last + 1})
				continue
			}
			branches = append(branches, inner...)
			outer, end := 0, len(f.lines)
			for _, g := range groups { // the closest branch around this one
				for b := 0; b+1 < len(g); b++ {
					if g[b] < group[0] && last < g[b+1] && g[b] >= outer {
						outer, end = f.directiveEnd(g[b]), g[b+1]
					}
				}
			}
			if live == 1 && !unclear && !m.isGuard(f, group[0], last) && !off(liveFrom, liveTo, outer, end) {
				for _, i := range group {
					wrappers = append(wrappers, span{path: path, start: i, end: f.directiveEnd(i)})
				}
			}
		}
	}
	return branches, wrappers
}

var ifndefRe = regexp.MustCompile(`^#\s*(?:ifndef\s+|if\s*!\s*defined\s*\(?\s*)(\w+)`)

// findGuard returns the line of the #ifndef and the line with the #define that keeps a header from being read
// twice, which is -1 if there is none.
func (f *file) findGuard() (from, at int) {
	name := ""
	for i, info := range f.infos {
		if info.code == "" {
			continue
		}
		if name != "" {
			if match := defineRe.FindStringSubmatch(info.code); match != nil && match[1] == name {
				return from, i
			}
			return 0, -1
		}
		match := ifndefRe.FindStringSubmatch(info.code)
		if match == nil {
			return 0, -1
		}
		name, from = match[1], i
	}
	return 0, -1
}

// isGuard reports whether an #if covers all of a file's code and starts with a
// #define, as in a header that protects itself from being included twice.
func (m *minimizer) isGuard(f *file, first, last int) bool {
	for i := f.directiveEnd(first); i < last; i++ {
		if code := f.infos[i].code; code != "" {
			if word := strings.TrimSpace(strings.TrimPrefix(code, "#")); !strings.HasPrefix(word, "define") {
				return false
			}
			break
		}
	}
	for i, w := range f.weight {
		if w > 0 && (i < first || i > last) {
			return false
		}
	}
	return true
}

// conditionalGroups returns, for each #if, the lines of its #if, #elif, #else
// and #endif.
func conditionalGroups(infos []lineInfo) [][]int {
	var stack, groups [][]int
	for i, info := range infos {
		if !info.directive || !strings.HasPrefix(info.code, "#") {
			continue
		}
		word := strings.TrimSpace(info.code[1:])
		switch {
		case strings.HasPrefix(word, "if"):
			stack = append(stack, []int{i})
		case strings.HasPrefix(word, "el") && len(stack) > 0:
			stack[len(stack)-1] = append(stack[len(stack)-1], i)
		case strings.HasPrefix(word, "endif") && len(stack) > 0:
			groups = append(groups, append(stack[len(stack)-1], i))
			stack = stack[:len(stack)-1]
		}
	}
	return groups
}

var sectionFlags = []string{"-ffunction-sections", "-fdata-sections", "-O0", "-fno-inline"}

// linkTraced compiles so that the linker can drop each unused function, and
// writes down which names are left in each program. It returns false if the
// command should run as usual instead.
func linkTraced(dir, cache, compiler string, args []string, plan compilePlan, ok bool) (int, bool) {
	if ok && plan.compileOnly && cache != "" {
		flags := append(append([]string{}, plan.flags...), sectionFlags...)
		return compileCached(cache, compiler, flags, plan.sources[0], plan.output, plan.deps), true
	}
	output := "a.out"
	for i, arg := range args {
		if arg == "-c" || arg == "-E" || arg == "-S" || arg == "-r" || strings.HasPrefix(arg, "-M") || arg == "-v" || arg == "--version" {
			return 0, false
		}
		if arg == "-o" && i+1 < len(args) {
			output = args[i+1]
		}
	}
	drop := "-Wl,--gc-sections"
	if runtime.GOOS == "darwin" {
		drop = "-Wl,-dead_strip"
	}
	link := append(append(append([]string{}, args...), sectionFlags...), drop)
	if exec.Command(compiler, link...).Run() != nil {
		if code := linkLoosely(compiler, link); code != 0 {
			if code := runTool(compiler, args); code != 0 {
				return code, true
			}
		}
	}
	// readelf also says which source file each private name is from.
	list := exec.Command("readelf", "-sW", output)
	if runtime.GOOS == "darwin" {
		list = exec.Command("nm", output)
	}
	if symbols, err := list.Output(); err == nil {
		if f, err := os.CreateTemp(dir, "symbols_"); err == nil {
			f.Write(symbols)
			f.Close()
		}
	}
	return 0, true
}

// symbolTable holds the names in the programs that were built. Names private to a
// source file are listed under its base name.
type symbolTable struct {
	global, any map[string]bool
	sources     map[string]bool // which files have names of their own here
	private     map[string]map[string]bool
}

func (t *symbolTable) read(listing string) {
	source := ""
	for _, line := range strings.Split(listing, "\n") {
		if runtime.GOOS == "darwin" {
			for _, name := range wordRe.FindAllString(line, -1) {
				t.any[strings.TrimPrefix(name, "_")] = true
			}
			continue
		}
		// Num: Value Size Type Bind Vis Ndx Name
		fields := strings.Fields(line)
		if len(fields) < 8 || fields[6] == "UND" {
			continue
		}
		name := fields[7]
		if fields[3] == "FILE" {
			source = filepath.Base(name)
			t.sources[source] = true
			continue
		}
		name, _, _ = strings.Cut(name, ".") // such as a static variable's "count.1"
		t.any[name] = true
		if fields[4] != "LOCAL" {
			t.global[name] = true
			continue
		}
		if t.private[source] == nil {
			t.private[source] = map[string]bool{}
		}
		t.private[source][name] = true
	}
}

// has reports whether the definition of name in path was used.
func (t *symbolTable) has(path, name string, infos []lineInfo) bool {
	if len(t.private) == 0 || filepath.Ext(path) != ".c" || !t.sources[filepath.Base(path)] {
		return t.any[name] // a header's functions are listed under the files that use them
	}
	if t.private[filepath.Base(path)][name] {
		return true
	}
	for _, info := range infos {
		if info.code != "" {
			if strings.HasPrefix(info.code, "static") {
				return false
			}
			break
		}
	}
	return t.global[name]
}

// unlinked returns the definitions that are in none of the programs built.
func (m *minimizer) unlinked() []span {
	dir, err := os.MkdirTemp("", "boil_symbols_")
	if err != nil {
		return nil
	}
	defer os.RemoveAll(dir)
	if !m.observe(func(string) {}, symbolsEnv+"="+dir) {
		return nil
	}
	linked := symbolTable{sources: map[string]bool{}, global: map[string]bool{}, any: map[string]bool{}, private: map[string]map[string]bool{}}
	entries, _ := os.ReadDir(dir)
	for _, entry := range entries {
		data, _ := os.ReadFile(filepath.Join(dir, entry.Name()))
		linked.read(string(data))
	}
	if !linked.any["main"] {
		return nil // the programs are stripped, or were linked some other way
	}
	var spans []span
	for _, path := range m.paths {
		f := m.files[path]
		// C++ names are encoded in the symbol table, so look at C only.
		if m.used != nil && m.used[path] == "" {
			continue
		}
		if ext := extension(path); (ext != ".c" && ext != ".h") || f.keep || m.current.gone[path] {
			continue
		}
		dead := m.current.dead[path]
		for _, u := range f.units {
			if len(u.names) == 0 || m.learned[u.names[len(u.names)-1]] {
				continue
			}
			var infos []lineInfo
			for i := u.start; i < u.end; i++ {
				if dead == nil || !dead[i] {
					infos = append(infos, f.infos[i])
				}
			}
			if isDefinition(infos) && !linked.has(path, u.names[len(u.names)-1], infos) {
				spans = append(spans, m.unitSpan(path, u))
			}
		}
	}
	return spans
}

// readCoverage finds the lines that gcc's coverage data knows, and those that ran.
func readCoverage(dir string) (known, ran map[string]map[int]bool) {
	known, ran = map[string]map[int]bool{}, map[string]map[int]bool{}
	var files []string
	filepath.WalkDir(dir, func(path string, entry fs.DirEntry, err error) error {
		if err == nil && filepath.Ext(path) == ".gcda" {
			files = append(files, path)
		}
		return nil
	})
	var mu sync.Mutex
	var wg sync.WaitGroup
	slots := make(chan bool, runtime.NumCPU())
	for _, path := range files {
		wg.Add(1)
		slots <- true
		go func(path string) {
			defer func() { <-slots; wg.Done() }()
			cmd := exec.Command("gcov", "--json-format", "--stdout", path)
			cmd.Dir = filepath.Dir(path)
			out, err := cmd.Output()
			if err != nil {
				return
			}
			decoder := json.NewDecoder(bytes.NewReader(out))
			for decoder.More() {
				var report struct {
					Cwd   string `json:"current_working_directory"`
					Files []struct {
						File  string `json:"file"`
						Lines []struct {
							Line  int     `json:"line_number"`
							Count float64 `json:"count"`
						} `json:"lines"`
					} `json:"files"`
				}
				if decoder.Decode(&report) != nil {
					return
				}
				mu.Lock()
				for _, f := range report.Files {
					name := f.File
					if !filepath.IsAbs(name) {
						name = filepath.Join(report.Cwd, name)
					}
					if known[name] == nil {
						known[name], ran[name] = map[int]bool{}, map[int]bool{}
					}
					for _, line := range f.Lines {
						known[name][line.Line] = true
						if line.Count > 0 {
							ran[name][line.Line] = true
						}
					}
				}
				mu.Unlock()
			}
		}(path)
	}
	wg.Wait()
	return known, ran
}

// unexecuted returns the blocks and the whole functions that the command never
// runs, according to gcc's coverage data.
func (m *minimizer) unexecuted(seen sight) (blocks, functions []span) {
	for path, lines := range seen.known {
		f := m.files[path]
		status := func(from, to int) (known, run bool) {
			for i := from; i < to; i++ {
				known = known || lines[i]
				run = run || seen.ran[path][i]
			}
			return known, run
		}
		var visit func(units []*unit, top bool)
		visit = func(units []*unit, top bool) {
			for n, u := range units {
				isKnown, isRun := status(u.start, u.end)
				switch {
				case top && f.mixed && !isDefinition(f.infos[u.start:u.end]):
					visit(u.children, false) // such as a grammar rule with its action
				case !isRun && isKnown && top:
					functions = append(functions, m.unitSpan(path, u))
				case !isRun && isKnown:
					blocks = append(blocks, m.unitSpan(path, u))
				case isRun && !top:
					branch := m.branchAt(path, u)
					if branch == nil {
						visit(u.children, false)
						continue
					}
					bodyKnown, bodyRun := status(branch.body, u.end)
					elseNext := n+1 < len(units) && elseRe.MatchString(strings.TrimLeft(m.firstCode(path, units[n+1]), "} "))
					if bodyKnown && !bodyRun && branch.pure && !elseNext {
						blocks = append(blocks, m.unitSpan(path, u))
					} else if branch.braces {
						visit(u.children, false)
					}
				case isRun:
					visit(u.children, false)
				}
			}
		}
		visit(f.units, true)
	}
	return blocks, functions
}

// branch describes an if, else, for, while or switch statement.
type branch struct {
	body   int  // the first line after the condition
	braces bool // whether the body is in braces
	pure   bool // whether the condition can go without changing anything else
}

var branchRe = regexp.MustCompile(`^(?:\}\s*)?(else\s+if|if|else|for|while|switch|do)\b`)
var sideEffectRe = regexp.MustCompile(`\w\s*\(|[^=!<>]=[^=]|\+\+|--`)

func (m *minimizer) firstCode(path string, u *unit) string {
	for i := u.start; i < u.end; i++ {
		if code := m.files[path].infos[i].code; code != "" && m.alive(path, i) {
			return code
		}
	}
	return ""
}

// branchAt returns nil if u is some other kind of statement.
func (m *minimizer) branchAt(path string, u *unit) *branch {
	f := m.files[path]
	match := branchRe.FindStringSubmatch(m.firstCode(path, u))
	if match == nil {
		return nil
	}
	b := &branch{body: u.end}
	// The condition runs until its brackets are closed.
	condition, depth, opened := "", 0, match[1] == "else" || match[1] == "do"
	for i := u.start; i < u.end; i++ {
		if !m.alive(path, i) || f.infos[i].directive {
			continue
		}
		code := f.infos[i].code
		condition += " " + code
		for _, ch := range code {
			if ch == '(' {
				depth++
				opened = true
			} else if ch == ')' {
				depth--
			}
		}
		if opened && depth <= 0 && code != "" {
			b.body = i + 1
			break
		}
	}
	b.braces = strings.HasSuffix(condition, "{")
	for i := b.body; i < u.end && !b.braces; i++ {
		if code := f.infos[i].code; code != "" && m.alive(path, i) {
			b.braces = strings.HasPrefix(code, "{")
			break
		}
	}
	if at := strings.Index(condition, "("); at >= 0 && strings.HasSuffix(match[1], "if") {
		b.pure = !sideEffectRe.MatchString(condition[at+1:])
	}
	return b
}

var labelRe = regexp.MustCompile(`^(\w+)\s*:(?:[^:]|$)`)
var gotoRe = regexp.MustCompile(`\bgoto\s+(\w+)`)

// withoutNeededLabels leaves out the spans with a label that a remaining goto
// jumps to.
func (m *minimizer) withoutNeededLabels(spans []span) []span {
	for {
		next, _ := m.apply(m.current, candidate{spans: spans})
		targets := map[string]map[int]map[string]bool{} // by file and function
		unitAt := func(path string, i int) int {
			units := m.files[path].units
			n := sort.Search(len(units), func(n int) bool { return units[n].end > i })
			return n
		}
		var kept []span
		for _, sp := range spans {
			f := m.files[sp.path]
			if targets[sp.path] == nil {
				targets[sp.path] = map[int]map[string]bool{}
				dead := next.dead[sp.path]
				for i, info := range f.infos {
					if dead != nil && dead[i] {
						continue
					}
					for _, match := range gotoRe.FindAllStringSubmatch(info.code, -1) {
						at := unitAt(sp.path, i)
						if targets[sp.path][at] == nil {
							targets[sp.path][at] = map[string]bool{}
						}
						targets[sp.path][at][match[1]] = true
					}
				}
			}
			needed := targets[sp.path][unitAt(sp.path, sp.start)]
			keep := false
			for i := sp.start; i < sp.end && len(needed) > 0; i++ {
				if match := labelRe.FindStringSubmatch(f.infos[i].code); match != nil && needed[match[1]] {
					keep = true
				}
			}
			if !keep {
				kept = append(kept, sp)
			}
		}
		if len(kept) == len(spans) {
			return spans
		}
		spans = kept
	}
}

// switches returns the #define lines that decide which code is compiled, with
// how much code each one controls.
func (m *minimizer) switches() []candidate {
	controls := map[string]int{}
	for _, path := range m.paths {
		f := m.files[path]
		if !isC(path) || m.current.gone[path] {
			continue
		}
		dead := m.current.dead[path]
		for _, group := range conditionalGroups(f.infos) {
			if dead != nil && dead[group[0]] {
				continue
			}
			size := 0
			for i := group[0]; i < group[len(group)-1]; i++ {
				if dead == nil || !dead[i] {
					size += f.weight[i]
				}
			}
			for _, i := range group[:len(group)-1] {
				for _, name := range f.wordsAt(i) {
					controls[name] += size
				}
			}
		}
	}
	var found []candidate
	for _, path := range m.paths {
		f := m.files[path]
		if !isC(path) || f.keep || m.current.gone[path] {
			continue
		}
		for i, info := range f.infos {
			match := defineRe.FindStringSubmatch(info.code)
			if match == nil || !info.directive || controls[match[1]] == 0 || strings.HasSuffix(info.code, "\\") {
				continue
			}
			found = append(found, candidate{spans: []span{{path: path, start: i, end: i + 1}}, priority: controls[match[1]]})
		}
	}
	return found
}
