package minimize

import (
	"encoding/json"
	"io/fs"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"runtime"
	"strconv"
	"strings"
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
	active := map[string]map[int]bool{}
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
		for n := range lines {
			result[full] = append(result[full], n)
		}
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
func (m *minimizer) observe(setting string, collect func(dir string)) bool {
	w, err := m.newWorker(m.current)
	if err != nil {
		return false
	}
	defer w.close()
	w.extraEnv = []string{setting}
	w.patient = true
	if ok, _ := w.runOutput(); !ok {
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

// lineSets turns line numbers in the current text into original line indexes.
func (m *minimizer) lineSets(dir string, seen map[string]map[int]bool) map[string]map[int]bool {
	result := map[string]map[int]bool{}
	for full, numbers := range seen {
		path, err := filepath.Rel(dir, full)
		if err != nil || m.files[path] == nil || !isC(path) || m.files[path].keep {
			continue
		}
		index := m.liveLines(path)
		set := map[int]bool{}
		for n := range numbers {
			if n >= 1 && n <= len(index) {
				set[index[n-1]] = true
			}
		}
		result[path] = set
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

// uncompiled returns two sets of deletions: branches of #if that were never
// compiled, and the #if lines around branches that always were.
func (m *minimizer) uncompiled() (branches, wrappers []span) {
	trace, err := os.MkdirTemp("", "boil_trace_")
	if err != nil {
		return nil, nil
	}
	defer os.RemoveAll(trace)
	seen := map[string]map[int]bool{}
	root := ""
	m.observe(traceEnv+"="+trace, func(dir string) {
		root = dir
		entries, _ := os.ReadDir(trace)
		for _, entry := range entries {
			data, _ := os.ReadFile(filepath.Join(trace, entry.Name()))
			var found map[string][]int
			if json.Unmarshal(data, &found) != nil {
				continue
			}
			for name, lines := range found {
				if seen[name] == nil {
					seen[name] = map[int]bool{}
				}
				for _, n := range lines {
					seen[name][n] = true
				}
			}
		}
	})
	for path, active := range m.lineSets(root, seen) {
		f := m.files[path]
		dead := m.current.dead[path]
		alive := func(i int) bool { return dead == nil || !dead[i] }
		generated := false
		for _, info := range f.infos {
			generated = generated || (info.directive && lineDirectiveRe.MatchString(info.code))
		}
		if generated || len(active) == 0 {
			continue // #line makes the compiler report some other file's lines
		}
		for _, group := range conditionalGroups(f.infos) {
			if !alive(group[0]) {
				continue
			}
			var inner []span
			live := 0
			for b := 0; b+1 < len(group); b++ {
				used := false
				for i := f.directiveEnd(group[b]); i < group[b+1]; i++ {
					used = used || (active[i] && alive(i))
				}
				if used {
					live++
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
				branches = append(branches, span{path: path, start: group[0], end: last + 1})
				continue
			}
			branches = append(branches, inner...)
			if live == 1 && !m.isGuard(f, group[0], last) {
				for _, i := range group {
					wrappers = append(wrappers, span{path: path, start: i, end: f.directiveEnd(i)})
				}
			}
		}
	}
	return branches, wrappers
}

// isGuard reports whether an #if covers all of a file's code, as in a header
// that protects itself from being included twice.
func (m *minimizer) isGuard(f *file, first, last int) bool {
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
		if code := runTool(compiler, args); code != 0 {
			return code, true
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
	if len(t.private) == 0 || filepath.Ext(path) != ".c" {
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
	if !m.observe(symbolsEnv+"="+dir, func(string) {}) {
		return nil
	}
	linked := symbolTable{global: map[string]bool{}, any: map[string]bool{}, private: map[string]map[string]bool{}}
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
		if ext := filepath.Ext(path); (ext != ".c" && ext != ".h") || f.keep || m.current.gone[path] {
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

// unexecuted returns the blocks and the whole functions that the command never
// runs, according to gcc's coverage data.
func (m *minimizer) unexecuted() (blocks, functions []span) {
	ran, known := map[string]map[int]bool{}, map[string]map[int]bool{}
	root := ""
	m.observe(coverEnv+"=1", func(dir string) {
		root = dir
		filepath.WalkDir(dir, func(path string, entry fs.DirEntry, err error) error {
			if err != nil || filepath.Ext(path) != ".gcda" {
				return nil
			}
			cmd := exec.Command("gcov", "--json-format", "--stdout", path)
			cmd.Dir = filepath.Dir(path)
			out, err := cmd.Output()
			if err != nil {
				return nil
			}
			decoder := json.NewDecoder(strings.NewReader(string(out)))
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
					break
				}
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
			}
			return nil
		})
	})
	knownLines, ranLines := m.lineSets(root, known), m.lineSets(root, ran)
	for path, lines := range knownLines {
		var visit func(units []*unit, top bool)
		visit = func(units []*unit, top bool) {
			for _, u := range units {
				isKnown, isRun := false, false
				for i := u.start; i < u.end; i++ {
					isKnown = isKnown || lines[i]
					isRun = isRun || ranLines[path][i]
				}
				switch {
				case isRun:
					visit(u.children, false)
				case isKnown && top:
					functions = append(functions, m.unitSpan(path, u))
				case isKnown:
					blocks = append(blocks, m.unitSpan(path, u))
				}
			}
		}
		visit(m.files[path].units, true)
	}
	return blocks, functions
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
