package minimize

import (
	"hash/fnv"
	"os"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
)

// Builds often compile a file that they make from tracked ones, by joining them
// or filling in a few words. What is known about its lines also holds for the
// lines they were copied from.

type place struct {
	path string
	line int // original index
}

// origins finds where the lines of generated files come from.
type origins struct {
	m     *minimizer
	s     *state
	three map[uint64]place // three lines in a row, to the first of them
}

// newOrigins looks at the text of the files in s.
func (m *minimizer) newOrigins(s *state) *origins {
	o := &origins{m: m, s: s, three: map[uint64]place{}}
	for _, path := range m.paths {
		f := m.files[path]
		if !f.holdsC() || s.gone[path] {
			continue
		}
		index := m.liveIn(s, path)
		for n := 0; n+2 < len(index); n++ {
			key, ok := threeLines(f.lines[index[n]], f.lines[index[n+1]], f.lines[index[n+2]])
			if !ok {
				continue
			}
			if _, double := o.three[key]; double {
				o.three[key] = place{} // it could be either
			} else {
				o.three[key] = place{path, index[n]}
			}
		}
	}
	return o
}

func threeLines(a, b, c string) (uint64, bool) {
	a, b, c = strings.TrimSpace(a), strings.TrimSpace(b), strings.TrimSpace(c)
	if len(a)+len(b)+len(c) < 12 {
		return 0, false
	}
	h := fnv.New64a()
	h.Write([]byte(a + "\n" + b + "\n" + c))
	return h.Sum64(), true
}

// of returns the origin of each line of a generated file, or an empty place.
func (o *origins) of(path string) []place {
	data, err := os.ReadFile(path)
	if err != nil {
		return o.named(filepath.Base(path))
	}
	lines := strings.Split(string(data), "\n")
	found := make([]place, len(lines))
	for n := 0; n+2 < len(lines); n++ {
		key, ok := threeLines(lines[n], lines[n+1], lines[n+2])
		at := o.three[key]
		if !ok || at.path == "" {
			continue
		}
		next := at
		for i := n; i < n+3; i++ {
			if found[i].path == "" {
				found[i] = next
			}
			next = o.next(next, 1)
		}
	}
	// Go on from there for as long as the lines are the same.
	same := func(n int, at place) bool {
		return at.path != "" && strings.TrimSpace(lines[n]) == strings.TrimSpace(o.m.files[at.path].lines[at.line])
	}
	for n := 1; n < len(lines); n++ {
		if found[n].path == "" && found[n-1].path != "" {
			if at := o.next(found[n-1], 1); same(n, at) {
				found[n] = at
			}
		}
	}
	for n := len(lines) - 2; n >= 0; n-- {
		if found[n].path == "" && found[n+1].path != "" {
			if at := o.next(found[n+1], -1); same(n, at) {
				found[n] = at
			}
		}
	}
	return found
}

// named returns the lines of the only tracked file with this name. A #line in a
// generated file often gives the name of what it was made from, without its
// directory, so there is no such file where the compiler looks.
func (o *origins) named(name string) (found []place) {
	only := ""
	for _, path := range o.m.paths {
		if filepath.Base(path) == name && !o.s.gone[path] && o.m.files[path].holdsC() {
			if only != "" {
				return nil
			}
			only = path
		}
	}
	if only == "" {
		return nil
	}
	for _, i := range o.m.liveIn(o.s, only) {
		found = append(found, place{only, i})
	}
	return found
}

// next returns the live line after or before at.
func (o *origins) next(at place, step int) place {
	if at.path == "" {
		return at
	}
	for i := at.line + step; i >= 0 && i < len(o.m.files[at.path].lines); i += step {
		if dead := o.s.dead[at.path]; dead == nil || !dead[i] {
			return place{at.path, i}
		}
	}
	return place{}
}

// holdsC reports whether a file is C, or something like a grammar with C in it.
func (f *file) holdsC() bool { return f.lines != nil && (isC(f.path) || f.mixed) }

// How a file gets into the program.
const (
	usedItself = "itself" // the compiler reads it
	usedCopied = "copied" // the compiler reads a file made from it
)

// notice records how each file is compiled, from the lines the preprocessor saw.
func (m *minimizer) notice(dir string, seen map[string]map[int]bool) {
	if len(seen) == 0 {
		return
	}
	m.used = map[string]string{}
	var from *origins
	for full := range seen {
		path, err := filepath.Rel(dir, full)
		if err != nil {
			continue
		}
		if m.files[path] != nil {
			m.used[path] = usedItself
			continue
		}
		if from == nil {
			from = m.newOrigins(m.current)
		}
		for _, at := range from.of(full) {
			if at.path != "" && m.used[at.path] == "" {
				m.used[at.path] = usedCopied
			}
		}
	}
}

var pathRe = regexp.MustCompile(`[\w.+/-]+`)

// listings finds the files that are mostly a list of other files, such as a
// manifest, and which lines name which file.
func (m *minimizer) listings() map[string][]span {
	named := map[string][]span{}
	for _, path := range m.paths {
		f := m.files[path]
		if f.keep || f.lines == nil || isC(path) || isMakefile(path) || m.current.gone[path] {
			continue
		}
		found := map[int]string{}
		lines := 0
		for i, line := range f.lines {
			if !m.alive(path, i) || strings.TrimSpace(line) == "" {
				continue
			}
			lines++
			for _, word := range pathRe.FindAllString(line, -1) {
				if word = strings.TrimPrefix(word, "./"); word != path && m.files[word] != nil {
					found[i] = word
					break
				}
			}
		}
		if len(found) < 10 || len(found)*2 < lines {
			continue
		}
		for i := range f.lines {
			if found[i] != "" {
				named[found[i]] = append(named[found[i]], span{path: path, start: i, end: i + 1})
			}
		}
	}
	return named
}

// dropUncompiledFiles deletes the files that the command opens but the compiler
// never sees. Some are needed, such as scripts that the build runs, but it is
// common to only take a checksum of them all.
func (m *minimizer) dropUncompiledFiles(workers []*worker) {
	if m.used == nil || m.expired() || m.runErr != nil {
		return
	}
	var files []span
	for _, path := range m.paths {
		f := m.files[path]
		if f.keep || m.current.gone[path] || m.used[path] != "" || isMakefile(path) || f.mode&os.ModeSymlink != 0 {
			continue
		}
		files = append(files, span{path: path, end: len(f.lines), whole: true})
	}
	// Those that no makefile mentions are the least likely to matter, and the most.
	words := map[string]bool{}
	for _, path := range m.paths {
		if f := m.files[path]; (isMakefile(path) || isC(path)) && !m.current.gone[path] {
			for i, line := range f.lines {
				if m.alive(path, i) {
					for _, word := range pathRe.FindAllString(line, -1) {
						words[filepath.Base(word)] = true
					}
				}
			}
		}
	}
	var mentioned, rest []span
	for _, sp := range files {
		if words[filepath.Base(sp.path)] {
			mentioned = append(mentioned, sp)
		} else {
			rest = append(rest, sp)
		}
	}
	m.note("found %d files that aren't compiled, and %d that are also mentioned", len(rest), len(mentioned))
	// Finding out which few lines are needed can wait until there is less to build.
	lines, _ := m.size(m.current)
	m.dropFileSpans(workers, rest, lines/50)
	m.dropFileSpans(workers, mentioned, lines/50)
}

// dropPostponed tries again the files that were left for later.
func (m *minimizer) dropPostponed(workers []*worker) {
	var files []span
	for _, sp := range m.postponed {
		if !m.current.gone[sp.path] {
			files = append(files, sp)
		}
	}
	m.postponed = nil
	if len(files) > 0 && !m.expired() && m.runErr == nil {
		m.dropFileSpans(workers, files, 0)
	}
}

// dropFileSpans deletes files, with what makefiles and listings say about them.
// It postpones sets that have fewer lines than smallest.
func (m *minimizer) dropFileSpans(workers []*worker, files []span, smallest int) {
	small := func(files []span) bool {
		if len(files) == 0 || smallest == 0 {
			return false
		}
		if _, lines := m.apply(m.current, candidate{spans: files}); lines >= smallest {
			return false
		}
		m.postponed = append(m.postponed, files...)
		return true
	}
	listed := m.listings()
	w := workers[0]
	w.keepGoing = true
	defer func() { w.keepGoing = false }()
	with := func(c []span) candidate {
		all := append([]span{}, c...)
		for _, sp := range c {
			all = append(append(all, m.mentions(sp.path)...), listed[sp.path]...)
		}
		return candidate{spans: all}
	}
	// Names in the errors are exact. Those of a rule that failed are only a hint.
	divide := func(files []span, s *state, output string) (guilty, rest []span) {
		for _, needed := range []map[string]bool{m.missingFiles(s, output), m.failedRules(s, output)} {
			guilty, rest = nil, nil
			for _, sp := range files {
				if needed[sp.path] || needed[filepath.Base(sp.path)] {
					guilty = append(guilty, sp)
				} else {
					rest = append(rest, sp)
				}
			}
			if len(guilty) > 0 {
				break
			}
		}
		return guilty, rest
	}
	var unsure []span
	for len(files) > 0 && !m.expired() && m.runErr == nil {
		if small(files) {
			files = nil
			break
		}
		ok, output := m.try(w, with(files))
		if ok {
			files = nil
			break
		}
		m.explain("Removing these files failed", output)
		guilty, rest := divide(files, w.state, output)
		if len(guilty) == 0 {
			break
		}
		unsure = append(unsure, guilty...)
		files = rest
	}
	var queue []candidate
	for _, set := range [][]span{files, unsure} {
		if len(set) > 0 && !small(set) {
			queue = append(queue, candidate{spans: set})
		}
	}
	narrow(m, workers, queue, func(c candidate) candidate { return with(c.spans) }, func(candidate) {},
		func(c candidate, output string) []candidate {
			if len(c.spans) == 1 {
				m.note("needs %s", c.spans[0].path)
				return nil
			}
			next, _ := m.apply(m.current, with(c.spans))
			guilty, rest := divide(c.spans, next, output)
			if len(guilty) == 0 || len(rest) == 0 {
				half := len(c.spans) / 2
				guilty, rest = c.spans[:half], c.spans[half:]
			}
			var parts []candidate
			for _, set := range [][]span{rest, guilty} {
				if !small(set) {
					parts = append(parts, candidate{spans: set})
				}
			}
			return parts
		})
}

var missingFileRe = regexp.MustCompile(`(?i)no such file|not found|no rule to make|(?:can(?:no|')t|couldn't|could not|unable to|failed to) (?:open|read|find|stat|access|load)`)

var failedRuleRe = regexp.MustCompile(`\[([^\s:\]]+):(\d+): `)

// failedRules returns what a makefile names in the rules that failed.
func (m *minimizer) failedRules(s *state, output string) map[string]bool {
	names := map[string]bool{}
	for _, match := range failedRuleRe.FindAllStringSubmatch(output, -1) {
		n, _ := strconv.Atoi(match[2])
		for _, word := range m.ruleWords(s, filepath.Clean(match[1]), n) {
			names[filepath.Base(word)] = true
		}
	}
	return names
}

// missingFiles returns the words of the errors that look like a file is missing,
// and what the rules that make those files use.
func (m *minimizer) missingFiles(s *state, output string) map[string]bool {
	names := map[string]bool{}
	for _, line := range strings.Split(output, "\n") {
		if missingFileRe.MatchString(line) {
			for _, word := range pathRe.FindAllString(line, -1) {
				word = strings.TrimSuffix(filepath.Clean(word), ".")
				names[word], names[filepath.Base(word)] = true, true
			}
		}
	}
	// A missing file may be one that a rule should have made.
	var made []string
	for _, path := range m.paths {
		f := m.files[path]
		if !isMakefile(path) || m.current.gone[path] {
			continue
		}
		for _, u := range f.units {
			for i := u.start; i < u.end && !strings.HasSuffix(f.lines[i], "\n"); i++ {
				target := strings.TrimSpace(f.lines[i])
				if !strings.HasSuffix(target, ":") || !names[filepath.Base(strings.TrimSuffix(target, ":"))] {
					continue
				}
				for j := u.start; j < u.end; j++ {
					if m.alive(path, j) {
						made = append(made, pathRe.FindAllString(f.lines[j], -1)...)
					}
				}
			}
		}
	}
	for _, word := range made {
		names[filepath.Base(word)] = true
	}
	return names
}

// ruleWords returns what the makefile rule at line n of the text in s names, even
// if that is deleted there.
func (m *minimizer) ruleWords(s *state, path string, n int) (words []string) {
	f := m.files[path]
	if f == nil || !isMakefile(path) {
		return nil
	}
	line := 1
	for i, piece := range f.lines {
		if dead := s.dead[path]; dead != nil && dead[i] {
			continue
		}
		if line == n {
			if u := f.unitAt(i); u != nil {
				for j := u.start; j < u.end; j++ {
					if m.alive(path, j) {
						words = append(words, pathRe.FindAllString(f.lines[j], -1)...)
					}
				}
			}
			return words
		}
		if strings.HasSuffix(piece, "\n") {
			line++
		}
	}
	return nil
}
