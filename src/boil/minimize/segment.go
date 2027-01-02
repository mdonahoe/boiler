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

func usesBraces(path string) bool { return braceExts[extension(path)] }
func isC(path string) bool        { return cExts[extension(path)] }

// extension looks past the end of a template's name, as in config.h.in.
func extension(path string) string { return filepath.Ext(strings.TrimSuffix(path, ".in")) }

var wordRe = regexp.MustCompile(`[A-Za-z_][A-Za-z0-9_]*`)

// lineInfo describes one line with comments and string contents blanked out.
type lineInfo struct {
	code      string
	low, net  int  // lowest and final bracket depth, relative to the line's start
	directive bool // C preprocessor line, including continuations
	open      bool // whether a comment goes on after the line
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
		infos[i] = lineInfo{code: strings.TrimSpace(code.String()), low: low, net: depth, directive: directive, open: inComment}
	}
	return infos
}

// commentTails finds the comments that start on a line with code and end on a
// later one. What follows the code isn't part of the next statement.
func commentTails(infos []lineInfo) (tails [][2]int) {
	for i := 0; i < len(infos); i++ {
		if infos[i].code == "" || !infos[i].open {
			continue
		}
		last := i + 1
		for last < len(infos)-1 && infos[last].open && infos[last].code == "" {
			last++
		}
		if last < len(infos) {
			tails = append(tails, [2]int{i, last})
		}
		i = last - 1
	}
	return tails
}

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

// segment splits a file into nested units.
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

// acrossBranches returns the depth after a directive: each branch of an #if starts
// at the depth that the #if was at.
func acrossBranches(code string, atIf []int, depth int) ([]int, int) {
	word := strings.TrimSpace(strings.TrimPrefix(code, "#"))
	switch {
	case strings.HasPrefix(word, "if"):
		return append(atIf, depth), depth
	case strings.HasPrefix(word, "el") && len(atIf) > 0:
		return atIf, atIf[len(atIf)-1]
	case strings.HasPrefix(word, "endif") && len(atIf) > 0:
		return atIf[:len(atIf)-1], depth
	}
	return atIf, depth
}

// balanced reports whether the brackets of a file match, whichever branch of each
// #if is taken. If not, a closing brace in the first column has to end a unit.
func balanced(infos []lineInfo) bool {
	depth := 0
	var atIf []int
	after := []int{} // the depth at the end of the first branch of each open #if, or -1
	for _, info := range infos {
		if !info.directive {
			if depth+info.low < 0 {
				return false
			}
			depth += info.net
			continue
		}
		word := strings.TrimSpace(strings.TrimPrefix(info.code, "#"))
		ended := depth
		if n := len(after) - 1; n >= 0 && (strings.HasPrefix(word, "el") || strings.HasPrefix(word, "endif")) {
			if after[n] >= 0 && after[n] != ended {
				return false
			}
			after[n] = ended
		}
		atIf, depth = acrossBranches(info.code, atIf, depth)
		switch {
		case strings.HasPrefix(word, "if"):
			after = append(after, -1)
		case strings.HasPrefix(word, "endif") && len(after) > 0:
			after = after[:len(after)-1]
		}
	}
	return depth == 0
}

func segmentBraces(lines []string, infos []lineInfo, from, to int, top bool) []*unit {
	var units []*unit
	start, first, depth := from, -1, 0
	previous := -1 // the last line with code on it
	exact := top && balanced(infos[from:to])
	var atIf []int // the depth at each #if that is open
	flush := func(end int) {
		if first >= 0 {
			u := &unit{start: start, end: end}
			if end-first >= 3 {
				// The body starts after the opening brace, which may be on its own line.
				// Without one, this is a single statement over several lines.
				for i := first; i < end-1; i++ {
					if !infos[i].directive && strings.Contains(infos[i].code, "{") {
						u.children = segmentBraces(lines, infos, i+1, end-1, false)
						break
					}
				}
			}
			units = append(units, u)
		}
		start, first, depth = end, -1, 0
	}
	for i := from; i < to; i++ {
		info := infos[i]
		if info.directive {
			if exact {
				atIf, depth = acrossBranches(info.code, atIf, depth)
			}
			if top && first >= 0 && depth == 0 && (apartRe.MatchString(info.code) ||
				(first == previous && loneCallRe.MatchString(infos[first].code))) {
				flush(previous + 1) // a macro call with no semicolon after it
			}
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
		previous = i
		if !top && depth+info.low < 0 {
			// "} else {": the branch it opens runs to the next such line.
			flush(i)
			// Its condition may go on for several lines, until the brace.
			head := i
			if open := info.net - info.low; open > 0 && !strings.Contains(info.code, "{") {
				for n := i + 1; n < to && open > 0; n++ {
					open += infos[n].net
					if strings.HasSuffix(infos[n].code, "{") {
						head = n
						break
					}
				}
			}
			end := head + 1
			d := 0
			for end < to {
				if d+infos[end].low < 0 {
					break
				}
				d += infos[end].net
				end++
			}
			units = append(units, &unit{start: i, end: end, children: segmentBraces(lines, infos, head+1, end, false)})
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
		if top && first == i && macroLineRe.MatchString(info.code) && !opensNext(infos, i+1, to) {
			flush(i + 1) // such as DEFINE_LIST(name), with no semicolon
			continue
		}
		depth += info.net
		if top && !exact && strings.HasPrefix(lines[i], "}") && !indentedNext(lines, infos, i+1, to) {
			// Recover from brackets left unbalanced by #if branches. The line may
			// open a new one, as in "} table[] = {".
			depth = info.net - info.low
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

// These never come in the middle of a declaration.
var apartRe = regexp.MustCompile(`^#\s*(?:include|define|undef)\b`)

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

// indentedNext reports whether the next code from line i on is indented, so that
// a brace at the start of the line before doesn't end the function.
func indentedNext(lines []string, infos []lineInfo, i, to int) bool {
	for ; i < to; i++ {
		if infos[i].code != "" && !infos[i].directive {
			return lines[i][0] == ' ' || lines[i][0] == '\t'
		}
	}
	return false
}

// opensNext reports whether the next code from line i on is an opening brace.
func opensNext(infos []lineInfo, i, to int) bool {
	for ; i < to; i++ {
		if infos[i].code != "" {
			return strings.HasPrefix(infos[i].code, "{")
		}
	}
	return false
}

var macroLineRe = regexp.MustCompile(`^(?:static\s+)?[A-Z][A-Z0-9_]*\s*\(.*\)$`)
var loneCallRe = regexp.MustCompile(`^\w+\s*\(.*\)$`)
var reservedRe = regexp.MustCompile(`^_[A-Z_]`)
var functionTypeRe = regexp.MustCompile(`^typedef\b[^(]*\(\s*(\w+)\s*\)\s*\(`)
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
					if reservedRe.MatchString(m[1]) {
						return nil // such as _GNU_SOURCE, which changes system headers
					}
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
		if open, end := strings.Index(code, "{"), strings.LastIndex(code, "}"); open >= 0 && end > open && !strings.Contains(code[:open], "(") {
			for _, item := range strings.Split(code[open+1:end], ",") {
				if w := wordRe.FindString(item); w != "" {
					names = append(names, w)
				}
			}
		}
	}
	// Keep only what is outside braces, and cut any initializer.
	decl := outsideBraces(code)
	if eq := strings.Index(decl, "="); eq >= 0 {
		decl = decl[:eq]
	}
	decl = skipLeadingMacro(decl)
	if m := functionTypeRe.FindStringSubmatch(decl); m != nil {
		return append(names, m[1])
	}
	if open := strings.Index(decl, "("); open >= 0 && !strings.HasPrefix(strings.TrimSpace(decl[open+1:]), "*") {
		words := wordRe.FindAllString(decl[:open], -1)
		if len(words) == 0 {
			return names
		}
		if first := words[len(words)-1]; (!strings.Contains(code, "{") || strings.HasSuffix(code, ";")) && (len(words) == 1 ||
			(len(words) == 2 && words[0] == "static" && strings.ToUpper(first) == first)) {
			return nil // a macro call, such as DEFINE_LIST(name); it can define anything
		}
		return append(names, words[len(words)-1])
	} else if open >= 0 {
		// typedef int (*name)(...)
		if w := wordRe.FindString(decl[open:]); w != "" {
			return append(names, w)
		}
		return names
	}
	decl = arrayRe.ReplaceAllString(decl, " ")
	if strings.Contains(decl, ",") {
		// Several at once, which can only go together.
		for _, part := range strings.Split(decl, ",") {
			if words := wordRe.FindAllString(part, -1); len(words) > 0 {
				names = append(names, words[len(words)-1])
			}
		}
		return names
	}
	if words := wordRe.FindAllString(decl, -1); len(words) > 1 {
		names = append(names, words[len(words)-1])
	}
	return names
}

var arrayRe = regexp.MustCompile(`\[[^\]]*\]`)

func outsideBraces(code string) string {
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
	return flat.String()
}

var leadingMacroRe = regexp.MustCompile(`^\s*(?:(?:static|inline|extern|const|__inline|__inline__)\s+)*[A-Za-z_]\w*\s*\(`)
var declaratorRe = regexp.MustCompile(`^\s*[A-Za-z_][\w\s]*[\s*]\w+\s*\(`)

// skipLeadingMacro drops a macro call that comes before the type, such as
// PRINTF(1) in "static inline PRINTF(1) int log_it(const char *s)".
func skipLeadingMacro(decl string) string {
	loc := leadingMacroRe.FindStringIndex(decl)
	if loc == nil {
		return decl
	}
	depth := 1
	for i := loc[1]; i < len(decl); i++ {
		switch decl[i] {
		case '(':
			depth++
		case ')':
			depth--
		}
		if depth == 0 {
			rest := skipLeadingMacro(decl[i+1:])
			if rest != decl[i+1:] || declaratorRe.MatchString(rest) {
				return rest
			}
			break
		}
	}
	return decl
}

// isDefinition reports whether a top-level C unit is a function with a body, or
// a variable with an initial value. Those end up in the program if it uses them.
func isDefinition(infos []lineInfo) bool {
	var parts []string
	for _, info := range infos {
		if info.directive {
			if len(parts) == 0 {
				return false
			}
			continue
		}
		if info.code != "" {
			parts = append(parts, info.code)
		}
	}
	code := strings.Join(parts, " ")
	if strings.HasPrefix(code, "typedef") {
		return false
	}
	if tagRe.MatchString(code) && strings.Contains(outsideBraces(code), "=") {
		return true // struct x { ... } table[] = { ... }
	}
	end := strings.IndexAny(code, "{=")
	if end < 0 {
		return false
	}
	head := skipLeadingMacro(code[:end])
	if open := strings.Index(head, "("); open >= 0 {
		head = head[:open]
	} else if code[end] == '{' {
		return false // a type
	}
	return len(wordRe.FindAllString(head, -1)) > 1 // a type and a name
}

// conditionals returns the [start, end) ranges of each #if ... #endif.
func conditionals(infos []lineInfo) [][2]int {
	var stack []int
	var ranges [][2]int
	for i, info := range infos {
		if !info.directive || !strings.HasPrefix(info.code, "#") {
			continue // or a later line of a macro, which may start with "if"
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
