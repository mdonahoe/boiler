package minimize

import (
	"path/filepath"
	"regexp"
	"sort"
	"strconv"
	"strings"
)

// This file works out from a failed trial which of the deletions in it were at
// fault. A large trial can then be repeated without those, instead of being
// split up until each part is small.

// complaint is one error of a failed build.
type complaint struct {
	text    string // the line with the error
	path    string // where it is, if it says so
	line    int
	excerpt string // the code the compiler shows below it
}

var placeRe = regexp.MustCompile(`^(?:\S*ld: )?([^\s:]+):(?:(\d+):(?:\d+:)? (?:fatal )?error:|\(\.text)`)
var excerptRe = regexp.MustCompile(`^\s*\d+ \| ?(.*)`)

// One of these can make the compiler misread everything after it.
var derailsRe = regexp.MustCompile(`error: (?:expected|unterminated|invalid storage|redefinition|conflicting|.else. without|missing|stray|#e)|end of input|No such file|not within`)

// These say what is missing. Others may only follow from an earlier error.
var exactRe = regexp.MustCompile(`undeclared|undefined reference|unknown type name|label |incomplete|implicit declaration|No rule|storage size`)

// complaints lists the different errors in output that are worth acting on.
func complaints(output string) []complaint {
	var found []complaint
	seen := map[string]bool{}
	runs := strings.Split(output, compileMark)
	if len(runs) > 1 {
		runs = runs[1:] // what comes before is the same, mixed up
	}
	for _, run := range runs {
		lines := strings.Split(run, "\n")
		first := true
		for i, line := range lines {
			if !complaintRe.MatchString(line) {
				continue
			}
			wanted := (first || exactRe.MatchString(line)) && !seen[line]
			first = false
			if wanted {
				seen[line] = true
				c := complaint{text: hintRe.ReplaceAllString(line, "")}
				if match := placeRe.FindStringSubmatch(line); match != nil {
					c.path = filepath.Clean(match[1])
					c.line, _ = strconv.Atoi(match[2])
				}
				for j := i + 1; j < len(lines) && j < i+3; j++ {
					if match := excerptRe.FindStringSubmatch(lines[j]); match != nil {
						c.excerpt = match[1]
						break
					}
				}
				found = append(found, c)
			}
			if derailsRe.MatchString(line) {
				break
			}
		}
	}
	return found
}

// blamer finds the spans that errors come from. It indexes them once, as there
// can be thousands of both.
type blamer struct {
	m       *minimizer
	spans   []span
	defines map[string][]int // the spans that are called this
	starts  map[string][]int // the spans with this in their first lines
	byPath  map[string][]int
	live    map[string][]int
	state   *state
	dir     string // where the trial was built, if it is still there
	from    *origins
	copies  map[string][]place
	guarded map[string][]int // the deleted #if lines around each word
}

func (m *minimizer) newBlamer(s *state, spans []span, namesOf func(span) map[string]bool) *blamer {
	b := &blamer{m: m, spans: spans, state: s, defines: map[string][]int{}, starts: map[string][]int{}, byPath: map[string][]int{}, live: map[string][]int{}}
	for i, sp := range spans {
		b.byPath[sp.path] = append(b.byPath[sp.path], i)
		for name := range namesOf(sp) {
			b.defines[name] = append(b.defines[name], i)
		}
		for name := range m.definedIn(sp) {
			b.defines[name] = append(b.defines[name], i)
		}
		for name := range m.declared(sp) {
			b.starts[name] = append(b.starts[name], i)
		}
	}
	return b
}

// in says which worker ran the trial.
func (b *blamer) in(w *worker) *blamer {
	b.dir = w.dir
	return b
}

// blame returns the indexes of the spans behind the errors, and how many errors
// it could not explain.
func (b *blamer) blame(output string) (guilty map[int]bool, unexplained int) {
	guilty = map[int]bool{}
	add := func(list []int) bool {
		for _, i := range list {
			guilty[i] = true
		}
		return len(list) > 0
	}
	vague := map[string]int{}
	for _, c := range complaints(output) {
		// Names come first, as they are exact.
		names := quotedNames(c.text)
		if len(names) == 0 && c.path != "" {
			// One missing line can set off an error on each line after it.
			if vague[c.path]++; vague[c.path] > 2 {
				continue
			}
		}
		c = b.original(c)
		found := b.inFunction(c, names)
		if !found.exact {
			for name := range names {
				found.spans = append(found.spans, b.defines[name]...)
				found.exact = found.exact || len(b.defines[name]) > 0
			}
		}
		if !found.exact {
			for name := range names {
				if !commonWords[name] {
					found.spans = append(found.spans, b.starts[name]...)
				}
			}
		}
		if len(found.spans) == 0 && strings.Contains(c.text, " arguments to function ") {
			continue // the function is there, so what is missing isn't near
		}
		if len(found.spans) == 0 {
			found.spans = b.around(names)
		}
		if len(found.spans) == 0 {
			found.spans = b.near(c)
		}
		if len(found.spans) == 0 {
			for _, name := range wordRe.FindAllString(c.excerpt, -1) {
				found.spans = append(found.spans, b.defines[name]...)
			}
		}
		if len(found.spans) == 0 && c.path != "" {
			found.spans = b.byPath[c.path]
		}
		if !add(found.spans) {
			unexplained++
		}
	}
	if len(guilty) == 0 {
		add(b.inFailedRules(output))
	}
	return guilty, unexplained
}

// inFailedRules finds the spans in the source of what a failed makefile rule ran
// or read, as the build may run a program that it made. It looks at what the rule
// names, then at what makes that, and so on. It skips anything that is most of them.
func (b *blamer) inFailedRules(output string) (found []int) {
	names := b.m.failedRules(b.state, output)
	if len(names) == 0 {
		return nil
	}
	makes := b.m.makefileIndex()
	for depth := 0; depth < 5; depth++ {
		stems := map[string]bool{}
		for name := range names {
			stems[stem(name)] = true
		}
		found = nil
		for path, list := range b.byPath {
			if stems[stem(path)] {
				found = append(found, list...)
			}
		}
		if len(found) > 0 && len(found)*2 <= len(b.spans) {
			return found
		}
		next := map[string]bool{}
		for name := range names {
			for _, word := range makes[name] {
				next[word] = true
			}
		}
		names = next
	}
	return nil
}

// makefileIndex maps each variable and target to the words it is made from.
func (m *minimizer) makefileIndex() map[string][]string {
	index := map[string][]string{}
	for _, path := range m.paths {
		f := m.files[path]
		if !isMakefile(path) || m.current.gone[path] {
			continue
		}
		for _, u := range f.units {
			text := ""
			for i := u.start; i < u.end; i++ {
				if m.alive(path, i) {
					text += f.lines[i]
				}
			}
			text = strings.TrimSpace(text)
			if at := strings.IndexAny(text, ":=?+"); at > 0 && !strings.HasPrefix(text, "#") {
				words := pathRe.FindAllString(text[at:], -1)
				for i := range words {
					words[i] = filepath.Base(words[i])
				}
				for _, name := range pathRe.FindAllString(text[:at], -1) {
					index[filepath.Base(name)] = append(index[filepath.Base(name)], words...)
				}
			}
		}
	}
	return index
}

func stem(path string) string {
	name, _, _ := strings.Cut(filepath.Base(path), ".")
	return name
}

type culprits struct {
	spans []int
	exact bool
}

// original turns a place in a file that the build made into where that came from.
func (b *blamer) original(c complaint) complaint {
	if b.dir == "" || c.path == "" || c.line < 1 || b.m.files[c.path] != nil {
		return c
	}
	if b.from == nil {
		b.from = b.m.newOrigins(b.state)
		b.copies = map[string][]place{}
	}
	if b.copies[c.path] == nil {
		b.copies[c.path] = append(b.from.of(filepath.Join(b.dir, c.path)), place{})
	}
	if lines := b.copies[c.path]; c.line <= len(lines) && lines[c.line-1].path != "" {
		at := lines[c.line-1]
		c.path, c.line = at.path, sort.SearchInts(b.m.liveIn(b.state, at.path), at.line)+1
	}
	return c
}

// at turns the place of an error into the file and the original line index.
func (b *blamer) at(c complaint) (*file, []int, int) {
	f := b.m.files[c.path]
	if f == nil || c.line < 1 || len(b.byPath[c.path]) == 0 {
		return nil, nil, 0
	}
	if b.live[c.path] == nil {
		b.live[c.path] = b.m.liveIn(b.state, c.path)
	}
	index := b.live[c.path]
	if c.line > len(index) {
		return nil, nil, 0
	}
	return f, index, c.line - 1
}

// inFunction finds the deleted parts of the function with the error that mention
// what it is missing, such as a variable or a label.
func (b *blamer) inFunction(c complaint, names map[string]bool) (found culprits) {
	f, index, n := b.at(c)
	if f == nil || len(names) == 0 {
		return found
	}
	u := f.unitAt(index[n])
	if u == nil {
		return found
	}
	label := strings.Contains(c.text, "label ")
	for _, i := range b.byPath[c.path] {
		sp := b.spans[i]
		if sp.start < u.start || sp.end > u.end || (sp.start == u.start && sp.end == u.end) {
			continue
		}
		for j := sp.start; j < sp.end; j++ {
			hit := false
			for _, word := range f.wordsAt(j) {
				hit = hit || (names[word] && !commonWords[word])
			}
			if match := labelRe.FindStringSubmatch(f.infos[j].code); label && (match == nil || !names[match[1]]) {
				hit = false
			}
			if hit {
				found.spans = append(found.spans, i)
				found.exact = true
				break
			}
		}
	}
	return found
}

// around finds the deleted #if lines around what is left of a name's definition.
func (b *blamer) around(names map[string]bool) (found []int) {
	if b.guarded == nil {
		b.guarded = map[string][]int{}
		for path, list := range b.byPath {
			f := b.m.files[path]
			starts := map[int]int{}
			for _, i := range list {
				if sp := b.spans[i]; sp.start < len(f.infos) && f.infos[sp.start].directive {
					starts[sp.start] = i
				}
			}
			for _, group := range f.groups {
				i, ok := starts[group[0]]
				if !ok {
					continue
				}
				last := group[len(group)-1]
				for j := group[0] + 1; j < last; j++ {
					for _, word := range f.wordsAt(j) {
						if at := b.guarded[word]; len(at) == 0 || at[len(at)-1] != i {
							b.guarded[word] = append(b.guarded[word], i)
						}
					}
				}
			}
		}
	}
	for name := range names {
		if !commonWords[name] {
			found = append(found, b.guarded[name]...)
		}
	}
	return found
}

// near finds the spans that touch the code around an error, or failing that, the
// closest one in the same function.
func (b *blamer) near(c complaint) []int {
	f, index, n := b.at(c)
	if f == nil {
		return nil
	}
	touching := func(from, to int) (found []int) {
		for _, i := range b.byPath[c.path] {
			if b.spans[i].start < to && from < b.spans[i].end {
				found = append(found, i)
			}
		}
		return found
	}
	if found := touching(index[max(0, n-2)], index[min(len(index)-1, n+2)]+1); len(found) > 0 {
		return found
	}
	if u := f.unitAt(index[n]); u != nil {
		// A bracket or an else is usually missed below where it was deleted.
		found := touching(u.start, index[n]+1)
		if len(found) > 0 {
			sort.Slice(found, func(i, j int) bool { return b.spans[found[i]].start > b.spans[found[j]].start })
			return found[:1]
		}
		return touching(u.start, u.end)
	}
	return nil
}

// unitAt returns the top-level unit with line i.
func (f *file) unitAt(i int) *unit {
	n := sort.Search(len(f.units), func(n int) bool { return f.units[n].end > i })
	if n < len(f.units) && f.units[n].start <= i {
		return f.units[n]
	}
	return nil
}

// declared returns the names in the first lines of a C unit. This catches
// declarations that definedNames misreads.
func (m *minimizer) declared(sp span) map[string]bool {
	names := map[string]bool{}
	f := m.files[sp.path]
	if !isC(sp.path) || sp.whole || f.infos == nil {
		return names
	}
	shown := 0
	for i := sp.start; i < sp.end && shown < 3; i++ {
		code, _, body := strings.Cut(f.infos[i].code, "{")
		if code != "" {
			shown++
		}
		for _, word := range wordRe.FindAllString(code, -1) {
			if !commonWords[word] {
				names[word] = true
			}
		}
		if body {
			break
		}
	}
	return names
}

// without returns spans minus the guilty ones and what those use.
func (m *minimizer) without(spans []span, guilty map[int]bool) []span {
	var kept []span
	for i, sp := range spans {
		if !guilty[i] {
			kept = append(kept, sp)
		}
	}
	return m.withoutUses(spans, kept)
}
