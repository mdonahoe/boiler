// Package minimize shrinks a codebase by deleting code and checking that a
// command still passes. It only ever deletes whole lines and files.
package minimize

import (
	"path/filepath"
	"regexp"
	"strings"
)

// unit is a run of lines that can be deleted together: a function, a
// declaration, a statement, or an indented block.
type unit struct {
	start, end int      // line range [start, end), including leading comments
	names      []string // what a top-level unit defines; empty if unknown
	children   []*unit
}

var braceExts = map[string]bool{
	".c": true, ".h": true, ".cc": true, ".cpp": true, ".cxx": true, ".hpp": true, ".hh": true,
	".js": true, ".ts": true, ".go": true, ".rs": true, ".java": true, ".swift": true, ".cs": true,
}

var cExts = map[string]bool{
	".c": true, ".h": true, ".cc": true, ".cpp": true, ".cxx": true, ".hpp": true, ".hh": true,
}

func usesBraces(path string) bool { return braceExts[filepath.Ext(path)] }
func isC(path string) bool        { return cExts[filepath.Ext(path)] }

var wordRe = regexp.MustCompile(`[A-Za-z_][A-Za-z0-9_]*`)

// lineInfo describes one line with comments and string contents blanked out.
type lineInfo struct {
	code      string
	low, net  int  // lowest and final bracket depth, relative to the line's start
	directive bool // C preprocessor line, including continuations
}

func scanBraces(lines []string, c bool) []lineInfo {
	infos := make([]lineInfo, len(lines))
	inComment, continued := false, false
	for i, line := range lines {
		var code strings.Builder
		var quote byte
		depth, low := 0, 0
		directive := c && !inComment && (continued || strings.HasPrefix(strings.TrimSpace(line), "#"))
		for j := 0; j < len(line); j++ {
			ch := line[j]
			switch {
			case inComment:
				if ch == '*' && j+1 < len(line) && line[j+1] == '/' {
					inComment = false
					j++
				}
			case quote != 0:
				if ch == '\\' {
					j++
				} else if ch == quote {
					quote = 0
					code.WriteByte(ch)
				}
			case ch == '/' && j+1 < len(line) && line[j+1] == '/':
				j = len(line)
			case ch == '/' && j+1 < len(line) && line[j+1] == '*':
				inComment = true
				j++
			case ch == '"' || ch == '\'':
				quote = ch
				code.WriteByte(ch)
			default:
				if !directive {
					switch ch {
					case '{', '(', '[':
						depth++
					case '}', ')', ']':
						depth--
						if depth < low {
							low = depth
						}
					}
				}
				code.WriteByte(ch)
			}
		}
		continued = directive && strings.HasSuffix(strings.TrimRight(line, " \t\r\n"), "\\")
		infos[i] = lineInfo{code: strings.TrimSpace(code.String()), low: low, net: depth, directive: directive}
	}
	return infos
}

// segment splits a file into nested units.
// embedsC reports whether a file of some other kind, such as a yacc grammar,
// holds C code.
func embedsC(path string, lines []string) bool {
	if usesBraces(path) || isDoc(path) {
		return false
	}
	includes, closers := 0, 0
	for _, line := range lines {
		if strings.HasPrefix(line, "}") {
			closers++
		} else if strings.HasPrefix(line, "#") && includeRe.MatchString(line) {
			includes++
		}
	}
	return includes > 0 && closers > 0
}

func segment(path string, lines []string) []*unit {
	mixed := embedsC(path, lines)
	if usesBraces(path) || mixed {
		infos := scanBraces(lines, isC(path) || mixed)
		units := segmentBraces(lines, infos, 0, len(lines), true)
		if isC(path) {
			for _, u := range units {
				u.names = definedNames(infos[u.start:u.end])
			}
		}
		return units
	}
	return segmentIndent(lines, 0, len(lines))
}

func segmentBraces(lines []string, infos []lineInfo, from, to int, top bool) []*unit {
	var units []*unit
	start, first, depth := from, -1, 0
	flush := func(end int) {
		if first >= 0 {
			u := &unit{start: start, end: end}
			if end-first >= 3 {
				// The body starts after the opening brace, which may be on its own line.
				open := first
				for i := first; i < end-1; i++ {
					if !infos[i].directive && strings.Contains(infos[i].code, "{") {
						open = i
						break
					}
				}
				u.children = segmentBraces(lines, infos, open+1, end-1, false)
			}
			units = append(units, u)
		}
		start, first, depth = end, -1, 0
	}
	for i := from; i < to; i++ {
		info := infos[i]
		if info.directive {
			// A directive in the middle of a unit belongs to that unit.
			if first < 0 {
				end := i + 1
				for end < to && infos[end].directive && strings.HasSuffix(strings.TrimRight(lines[end-1], " \t\r\n"), "\\") {
					end++
				}
				units = append(units, &unit{start: start, end: end})
				start = end
				i = end - 1
			}
			continue
		}
		if info.code == "" {
			continue
		}
		if !top && depth+info.low < 0 {
			// "} else {": the branch it opens runs to the next such line.
			flush(i)
			end := i + 1
			d := 0
			for end < to {
				if d+infos[end].low < 0 {
					break
				}
				d += infos[end].net
				end++
			}
			units = append(units, &unit{start: i, end: end, children: segmentBraces(lines, infos, i+1, end, false)})
			start = end
			i = end - 1
			continue
		}
		if top && first < 0 && externRe.MatchString(info.code) {
			// extern "C" { wraps a whole file: look at what is inside it.
			units = append(units, &unit{start: start, end: i + 1})
			start = i + 1
			continue
		}
		if first < 0 {
			first = i
		}
		depth += info.net
		if top && strings.HasPrefix(lines[i], "}") {
			depth = 0 // recover from brackets left unbalanced by #if branches
		}
		if depth <= 0 {
			depth = 0
			last := info.code[len(info.code)-1]
			if last == ';' || last == '}' || last == ':' || last == ',' {
				flush(i + 1)
			}
		}
	}
	flush(to)
	return units
}

var externRe = regexp.MustCompile(`^extern\s*""\s*\{$`)

var closerRe = regexp.MustCompile(`^\s*(?:[}\])]+[;,]?|fi|done|esac|end|endif)\s*$`)

func segmentIndent(lines []string, from, to int) []*unit {
	var units []*unit
	indent := func(s string) int { return len(s) - len(strings.TrimLeft(s, " \t")) }
	start := from
	for i := from; i < to; i++ {
		if strings.TrimSpace(lines[i]) == "" {
			continue
		}
		base, end := indent(lines[i]), i+1
		for j := i + 1; j < to; j++ {
			if strings.TrimSpace(lines[j]) == "" {
				continue
			}
			if indent(lines[j]) <= base {
				break
			}
			end = j + 1
		}
		u := &unit{start: start, end: end}
		if end-i > 1 {
			u.children = segmentIndent(lines, i+1, end)
			// A block's closing line goes with it.
			if end < to && indent(lines[end]) == base && closerRe.MatchString(lines[end]) {
				end++
				u.end = end
			}
		}
		units = append(units, u)
		start, i = end, end-1
	}
	return units
}

var defineRe = regexp.MustCompile(`^#\s*define\s+([A-Za-z_]\w*)`)
var tagRe = regexp.MustCompile(`\b(?:struct|union|enum)\s+([A-Za-z_]\w*)\s*(?:\{|$)`)
var enumRe = regexp.MustCompile(`^(?:typedef\s+)?enum\b`)

// definedNames guesses which names a top-level C unit defines or declares. An
// empty result means "don't know", which keeps the unit alive. A wrong guess is
// harmless: the command decides whether a deletion is kept.
func definedNames(infos []lineInfo) []string {
	var parts []string
	for _, info := range infos {
		if info.code == "" {
			continue
		}
		if info.directive {
			if len(parts) == 0 {
				if m := defineRe.FindStringSubmatch(info.code); m != nil {
					return []string{m[1]}
				}
				return nil
			}
			continue
		}
		parts = append(parts, info.code)
	}
	code := strings.Join(parts, " ")
	if code == "" || strings.HasPrefix(code, `extern ""`) {
		return nil
	}
	var names []string
	if m := tagRe.FindStringSubmatch(code); m != nil {
		names = append(names, m[1])
	}
	if enumRe.MatchString(code) {
		if open, end := strings.Index(code, "{"), strings.LastIndex(code, "}"); open >= 0 && end > open {
			for _, item := range strings.Split(code[open+1:end], ",") {
				if w := wordRe.FindString(item); w != "" {
					names = append(names, w)
				}
			}
		}
	}
	// Keep only what is outside braces, and cut any initializer.
	var flat strings.Builder
	depth := 0
	for _, ch := range code {
		switch {
		case ch == '{':
			depth++
			flat.WriteByte(' ')
		case ch == '}':
			depth--
		case depth == 0:
			flat.WriteRune(ch)
		}
	}
	decl := flat.String()
	if eq := strings.Index(decl, "="); eq >= 0 {
		decl = decl[:eq]
	}
	if open := strings.Index(decl, "("); open >= 0 && !strings.HasPrefix(strings.TrimSpace(decl[open+1:]), "*") {
		words := wordRe.FindAllString(decl[:open], -1)
		if len(words) == 0 {
			return names
		}
		return append(names, words[len(words)-1])
	} else if open >= 0 {
		// typedef int (*name)(...)
		if w := wordRe.FindString(decl[open:]); w != "" {
			return append(names, w)
		}
		return names
	}
	if bracket := strings.Index(decl, "["); bracket >= 0 {
		decl = decl[:bracket]
	}
	if strings.Contains(decl, ",") {
		return nil // several declarators: leave it to the later, slower passes
	}
	if words := wordRe.FindAllString(decl, -1); len(words) > 1 {
		names = append(names, words[len(words)-1])
	}
	return names
}

// conditionals returns the [start, end) ranges of each #if ... #endif.
func conditionals(infos []lineInfo) [][2]int {
	var stack []int
	var ranges [][2]int
	for i, info := range infos {
		if !info.directive {
			continue
		}
		word := strings.TrimSpace(strings.TrimPrefix(info.code, "#"))
		if strings.HasPrefix(word, "if") {
			stack = append(stack, i)
		} else if strings.HasPrefix(word, "endif") && len(stack) > 0 {
			ranges = append(ranges, [2]int{stack[len(stack)-1], i + 1})
			stack = stack[:len(stack)-1]
		}
	}
	return ranges
}
