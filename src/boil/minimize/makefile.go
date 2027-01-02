package minimize

import (
	"path/filepath"
	"regexp"
	"strings"
)

// Makefiles name files in long lists, so they are split into words instead of
// lines. That lets a file's name be dropped together with the file.

func isMakefile(path string) bool {
	base := filepath.Base(path)
	return base == "Makefile" || base == "makefile" || base == "GNUmakefile" || filepath.Ext(base) == ".mk" || makePartRe.MatchString(base)
}

// makePartRe matches the names of files that makefiles include, such as config.mak.uname.
var makePartRe = regexp.MustCompile(`\.mak(?:\.|$)`)

var pieceRe = regexp.MustCompile(`[ \t]*[^ \t\n]+|[ \t]*\n|[ \t]+`)

// splitWords cuts text into words, keeping each newline as a piece of its own so
// that deleting words never joins two lines. starts[i] is the piece where line i
// begins.
func splitWords(text string) (pieces []string, starts []int) {
	for _, line := range strings.SplitAfter(text, "\n") {
		starts = append(starts, len(pieces))
		pieces = append(pieces, pieceRe.FindAllString(line, -1)...)
	}
	return pieces, append(starts, len(pieces))
}

func remapUnits(units []*unit, starts []int) {
	for _, u := range units {
		u.start, u.end = starts[u.start], starts[u.end]
		remapUnits(u.children, starts)
	}
}

// mentions finds where live makefile text names the file or its object file. If
// the file is the target of a rule, the whole rule is included.
func (m *minimizer) mentions(path string) []span {
	base := filepath.Base(path)
	object := strings.TrimSuffix(base, filepath.Ext(base)) + ".o"
	var spans []span
	// Whether other files have the same base name.
	shared := map[string]bool{}
	for _, p := range m.paths {
		if b := filepath.Base(p); p != path && strings.TrimSuffix(b, filepath.Ext(b)) == strings.TrimSuffix(base, filepath.Ext(base)) {
			shared[b], shared[strings.TrimSuffix(b, filepath.Ext(b))+".o"] = true, true
		}
	}
	for _, other := range m.paths {
		f := m.files[other]
		if !isMakefile(other) || f.keep || other == path || m.current.gone[other] || f.lines == nil {
			continue
		}
		for i, piece := range f.lines {
			word := strings.TrimSpace(piece)
			whole := strings.TrimRight(word, ":")
			if cut := strings.LastIndexAny(word, "/)}"); cut >= 0 {
				word = word[cut+1:]
			}
			name := strings.TrimRight(word, ":")
			if name != base && !(isC(path) && filepath.Ext(path) != ".h" && name == object) {
				continue
			}
			if shared[name] && !namesPath(whole, other, path) {
				continue // another file with the same name
			}
			target := name != word || (i+1 < len(f.lines) && strings.HasPrefix(strings.TrimSpace(f.lines[i+1]), ":"))
			sp := span{path: other, start: i, end: i + 1}
			if target {
				for _, u := range f.units {
					if u.start <= i && i < u.end {
						sp.start, sp.end = u.start, u.end
					}
				}
			}
			spans = append(spans, sp)
		}
	}
	return spans
}

// namesPath reports whether a word in a makefile, such as xdiff/xutils.o, means
// the file at path rather than another with the same base name.
func namesPath(word, makefile, path string) bool {
	stem := func(p string) string { return strings.TrimSuffix(p, filepath.Ext(p)) }
	if cut := strings.LastIndexAny(word, ")}"); cut >= 0 {
		// The directory is in a variable, so go by what follows it.
		return strings.HasSuffix("/"+stem(path), "/"+strings.TrimPrefix(stem(word[cut+1:]), "/")) && strings.Contains(path, "/")
	}
	word = stem(filepath.Clean(word))
	return word == stem(path) || filepath.Join(filepath.Dir(makefile), word) == stem(path)
}
