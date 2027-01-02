package minimize

import (
	"path/filepath"
	"regexp"
	"sort"
	"strings"
)

var anyIncludeRe = regexp.MustCompile(`^#\s*include\s*(?:"([^"]+)"|<([^>]+)>)`)

// includes knows what each file includes, and what it gets from that.
type includes struct {
	m       *minimizer
	closure map[string]map[string]bool // the headers that each one brings in, with itself
	defines map[string]map[string]bool // the names that each header defines
	words   map[string]map[string]bool // the names that each header mentions
}

func (m *minimizer) newIncludes() *includes {
	return &includes{m: m, closure: map[string]map[string]bool{}, defines: map[string]map[string]bool{}, words: map[string]map[string]bool{}}
}

// target returns the tracked file that line i of a file includes, or the name of a
// header of the system in angle brackets.
func (in *includes) target(path string, i int) string {
	info := in.m.files[path].infos[i]
	if !info.directive {
		return ""
	}
	match := anyIncludeRe.FindStringSubmatch(strings.TrimSpace(in.m.files[path].lines[i]))
	if match == nil {
		return ""
	}
	name := match[1] + match[2]
	alive := func(p string) bool { return in.m.files[p] != nil && !in.m.current.gone[p] }
	if own := filepath.Join(filepath.Dir(path), name); match[1] != "" && alive(own) {
		return own
	}
	if match[2] == "" || !isSystemInclude(in.m.files[path].lines[i]) {
		if clean := filepath.Clean(name); alive(clean) {
			return clean
		}
		only := ""
		for _, p := range in.m.paths {
			if strings.HasSuffix(p, "/"+name) && alive(p) {
				if only != "" {
					return "<" + name + ">" // it could be either
				}
				only = p
			}
		}
		if only != "" {
			return only
		}
	}
	return "<" + name + ">"
}

// of returns what an include of this header brings in.
func (in *includes) of(header string) map[string]bool {
	if found := in.closure[header]; found != nil {
		return found
	}
	found := map[string]bool{header: true}
	in.closure[header] = found // in case they include each other
	if f := in.m.files[header]; f != nil && f.infos != nil {
		for i := range f.infos {
			if in.m.alive(header, i) {
				if next := in.target(header, i); next != "" {
					for name := range in.of(next) {
						found[name] = true
					}
				}
			}
		}
	}
	return found
}

// read fills in what a header defines and mentions.
func (in *includes) read(header string) {
	if in.defines[header] != nil {
		return
	}
	defines, words := map[string]bool{}, map[string]bool{}
	in.defines[header], in.words[header] = defines, words
	f := in.m.files[header]
	if f == nil || f.infos == nil {
		return
	}
	for _, u := range f.units {
		if in.m.weightOf(in.m.unitSpan(header, u)) == 0 {
			continue
		}
		for _, name := range u.names {
			defines[name] = true
		}
	}
	for i := range f.infos {
		if in.m.alive(header, i) {
			for _, word := range f.wordsAt(i) {
				words[word] = true
			}
		}
	}
}

// unusedIn returns the lines of a .c file that include something it can do without.
func (in *includes) unusedIn(path string) (unused []span) {
	type include struct {
		line   int
		header string
	}
	f := in.m.files[path]
	var list []include
	words, all := map[string]bool{}, map[string]bool{}
	for i, info := range f.infos {
		if !in.m.alive(path, i) {
			continue
		}
		if header := in.target(path, i); header != "" {
			list = append(list, include{i, header})
			for name := range in.of(header) {
				all[name] = true
			}
		} else if info.code != "" {
			for _, word := range f.wordsAt(i) {
				words[word] = true
			}
		}
	}
	// What the needed headers mention is needed as well.
	needed := map[string]bool{}
	for changed := true; changed; {
		changed = false
		for header := range all {
			if needed[header] {
				continue
			}
			in.read(header)
			use := strings.HasPrefix(header, "<") // what it defines isn't known
			for name := range in.defines[header] {
				if use = use || words[name]; use {
					break
				}
			}
			if use {
				needed[header], changed = true, true
				for word := range in.words[header] {
					words[word] = true
				}
			}
		}
	}
	count := map[string]int{} // how many of the kept lines bring in each header
	for _, one := range list {
		for name := range in.of(one.header) {
			count[name]++
		}
	}
	for n := len(list) - 1; n >= 0; n-- {
		spare := !strings.HasPrefix(list[n].header, "<")
		for name := range in.of(list[n].header) {
			spare = spare && !(needed[name] && count[name] == 1)
		}
		if spare {
			unused = append(unused, span{path: path, start: list[n].line, end: list[n].line + 1})
			for name := range in.of(list[n].header) {
				count[name]--
			}
		}
	}
	return unused
}

var fromRe = regexp.MustCompile(`(?m)(?:^In file included from|^\s+from) ([^\s:]+):\d+`)

// dropIncludes deletes the #include lines that .c files can do without. If a file
// then fails to compile, it gets all of its own back.
func (m *minimizer) dropIncludes(workers []*worker) {
	if m.expired() || m.runErr != nil {
		return
	}
	in := m.newIncludes()
	byFile, defines := map[string][]span{}, map[string][]span{}
	total, flags := 0, 0
	for _, path := range m.paths {
		f := m.files[path]
		if extension(path) != ".c" || f.keep || f.infos == nil || m.current.gone[path] || m.used[path] != usedItself {
			continue
		}
		if spans := in.unusedIn(path); len(spans) > 0 {
			byFile[path] = spans
			total += len(spans)
		}
		// Settings for headers, such as #define DISABLE_WARNINGS
		for i, info := range f.infos {
			if info.directive && flagRe.MatchString(info.code) && m.alive(path, i) {
				defines[path] = append(defines[path], span{path: path, start: i, end: i + 1})
				flags++
			}
		}
	}
	m.note("found %d #include lines that %d files can do without", total, len(byFile))
	m.dropByFile(workers, byFile, "#include lines")
	m.note("found %d macros without a value in %d .c files", flags, len(defines))
	m.dropByFile(workers, defines, "macros without a value")
}

var flagRe = regexp.MustCompile(`^#\s*define\s+[a-zA-Z]\w*\s*$`)

// dropByFile deletes lines from many files at once. A file that fails to compile
// gets all of its own back.
func (m *minimizer) dropByFile(workers []*worker, byFile map[string][]span, what string) {
	total := len(byFile)
	w := workers[0]
	w.keepGoing = true
	defer func() { w.keepGoing = false }()
	for len(byFile) > 0 && !m.expired() && m.runErr == nil {
		var c candidate
		for _, path := range m.paths {
			c.spans = append(c.spans, byFile[path]...)
		}
		ok, output := m.try(w, c)
		if ok {
			return
		}
		m.explain("Removing "+what+" failed", output)
		before := len(byFile)
		for _, found := range complaints(output) {
			delete(byFile, found.path)
		}
		for _, match := range fromRe.FindAllStringSubmatch(output, -1) {
			delete(byFile, filepath.Clean(match[1]))
		}
		for _, found := range linkedRe.FindAllStringSubmatch(output, -1) {
			delete(byFile, filepath.Clean(found[1]))
		}
		if len(byFile) == before {
			break
		}
	}
	var files []string
	for path := range byFile {
		files = append(files, path)
	}
	sort.Strings(files)
	with := func(files []string) (c candidate) {
		for _, path := range files {
			c.spans = append(c.spans, byFile[path]...)
		}
		return c
	}
	narrow(m, workers, halves(files), with, func([]string) {}, func(files []string, _ string) [][]string {
		if len(files)*16 < total {
			return nil
		}
		return halves(files)
	})
}

// The linker names the source file in front of a missing name.
var linkedRe = regexp.MustCompile(`(?m)([\w./+-]+\.c):\(\.\w[^)]*\): undefined reference`)
