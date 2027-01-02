package minimize

import (
	"fmt"
	"os"
	"regexp"
	"sort"
	"strconv"
	"strings"
	"sync"
	"time"
)

// Many C projects can be built without some of their features, by defining a
// macro such as NO_FOO. This file looks for such macros, and turns on the ones
// that don't change what the command does, by deleting the code that they leave
// out and the #if lines themselves. All the files are settled together, including
// grammars that have %ifdef, as leaving out half of a feature rarely builds.

// truth is what is known about a condition when only one macro is known.
type truth int

const (
	maybe truth = iota
	no
	yes
)

func truthOf(b bool) truth {
	if b {
		return yes
	}
	return no
}

var conditionRe = regexp.MustCompile(`^[#%]\s*(ifdef|ifndef|if|elifdef|elifndef|elif|else|endif)\b(.*)`)
var conditionTokenRe = regexp.MustCompile(`[A-Za-z_]\w*|\d\w*|&&|\|\||[=!<>]=|<<|>>|\S`)

// evaluate works out the condition on a directive's line, for when macro is
// defined (as 1) or isn't, knowing nothing about any other macro.
func evaluate(directive, macro string, defined bool) truth {
	parts := conditionRe.FindStringSubmatch(strings.TrimSpace(directive))
	if parts == nil {
		return maybe
	}
	tokens := conditionTokenRe.FindAllString(strings.ReplaceAll(parts[2], "\\", " "), -1)
	e := &evaluator{tokens: tokens, macro: macro, defined: defined}
	switch parts[1] {
	case "else":
		return yes
	case "ifdef", "ifndef", "elifdef", "elifndef":
		if len(tokens) == 0 || tokens[0] != macro {
			return maybe
		}
		return truthOf(defined != strings.HasSuffix(parts[1], "ndef"))
	}
	result := e.or()
	if e.at < len(e.tokens) {
		return maybe // something this doesn't understand, such as ?:
	}
	return result.truth()
}

// value is a number in a condition, if it is known.
type value struct {
	known bool
	n     int
}

func (v value) truth() truth {
	if !v.known {
		return maybe
	}
	return truthOf(v.n != 0)
}

func number(b bool) value {
	if b {
		return value{true, 1}
	}
	return value{true, 0}
}

type evaluator struct {
	tokens  []string
	at      int
	macro   string
	defined bool
}

func (e *evaluator) next() string {
	if e.at < len(e.tokens) {
		return e.tokens[e.at]
	}
	return ""
}

func (e *evaluator) accept(token string) bool {
	if e.next() == token {
		e.at++
		return true
	}
	return false
}

func (e *evaluator) or() value {
	left := e.and()
	for e.accept("||") {
		right := e.and()
		if left.truth() == yes || right.truth() == yes {
			left = number(true)
		} else if left.known && right.known {
			left = number(false)
		} else {
			left = value{}
		}
	}
	return left
}

func (e *evaluator) and() value {
	left := e.compare()
	for e.accept("&&") {
		right := e.compare()
		if left.truth() == no || right.truth() == no {
			left = number(false)
		} else if left.known && right.known {
			left = number(true)
		} else {
			left = value{}
		}
	}
	return left
}

func (e *evaluator) compare() value {
	left := e.unary()
	for {
		op := e.next()
		switch op {
		case "", ")", "&&", "||", "?", ":", ",":
			return left
		}
		e.at++
		right := e.unary()
		if !left.known || !right.known {
			left = value{}
			continue
		}
		switch op {
		case "==":
			left = number(left.n == right.n)
		case "!=":
			left = number(left.n != right.n)
		case "<":
			left = number(left.n < right.n)
		case ">":
			left = number(left.n > right.n)
		case "<=":
			left = number(left.n <= right.n)
		case ">=":
			left = number(left.n >= right.n)
		default:
			left = value{} // arithmetic is rare here
		}
	}
}

func (e *evaluator) unary() value {
	token := e.next()
	e.at++
	switch {
	case token == "!":
		v := e.unary()
		if v.known {
			return number(v.n == 0)
		}
		return v
	case token == "(":
		v := e.or()
		if !e.accept(")") {
			e.skip()
			return value{}
		}
		return v
	case token == "defined":
		paren := e.accept("(")
		name := e.next()
		e.at++
		if paren {
			e.accept(")")
		}
		if name == e.macro {
			return number(e.defined)
		}
		return value{}
	case token == e.macro && e.next() != "(":
		return number(e.defined)
	}
	if n, err := strconv.ParseInt(strings.TrimRight(token, "uUlL"), 0, 64); err == nil {
		return value{true, int(n)}
	}
	if wordRe.MatchString(token) && e.accept("(") {
		e.skip()
	}
	return value{}
}

// skip moves past the next unmatched ")".
func (e *evaluator) skip() {
	for depth := 1; depth > 0 && e.at < len(e.tokens); e.at++ {
		switch e.tokens[e.at] {
		case "(":
			depth++
		case ")":
			depth--
		}
	}
}

// offSwitch is a macro that leaves code out when it is defined.
type offSwitch struct {
	name  string
	uses  []condition
	spans []span
	lines int
	names map[string]bool // what is defined in the code that it leaves out
}

// condition is one #if, up to its #endif.
type condition struct {
	path       string
	directives []int // the lines of its #if, #elif, #else and #endif
	text       []string
}

// conditions finds every #if and %if that is left.
func (m *minimizer) conditions() []condition {
	var found []condition
	for _, path := range m.paths {
		f := m.files[path]
		if f.keep || m.current.gone[path] || f.lines == nil || isDoc(path) || isMakefile(path) {
			continue
		}
		var stack []condition
		for i, info := range f.infos {
			if !m.alive(path, i) || info.code == "" || (info.code[0] != '%' && !(info.directive && info.code[0] == '#')) {
				continue
			}
			parts := conditionRe.FindStringSubmatch(info.code)
			if parts == nil {
				continue
			}
			text := info.code
			for j := i + 1; j < f.directiveEnd(i); j++ {
				text += " " + f.infos[j].code
			}
			if strings.HasPrefix(parts[1], "if") {
				stack = append(stack, condition{path: path})
			}
			if len(stack) == 0 {
				continue
			}
			top := &stack[len(stack)-1]
			top.directives = append(top.directives, i)
			top.text = append(top.text, text)
			if parts[1] == "endif" {
				found = append(found, *top)
				stack = stack[:len(stack)-1]
			}
		}
	}
	return found
}

// settle returns what to delete from c once macro is defined, and how many lines
// of code that takes out and brings in, compared to when it isn't.
func (m *minimizer) settle(c condition, macro string) (spans []span, lost, gained int) {
	f := m.files[c.path]
	branches := len(c.directives) - 1
	when := func(defined bool) []truth {
		states, decided := make([]truth, branches), false
		for b := range states {
			states[b] = evaluate(c.text[b], macro, defined)
			if decided {
				states[b] = no
			}
			decided = decided || states[b] == yes
		}
		return states
	}
	off, on := when(false), when(true)
	inside := func(b int) (from, to int) { return f.directiveEnd(c.directives[b]), c.directives[b+1] }
	taken, unknown := -1, 0
	for b := range on {
		from, to := inside(b)
		size := 0
		for i := from; i < to; i++ {
			if m.alive(c.path, i) {
				size += f.weight[i]
			}
		}
		if off[b] != no && on[b] == no {
			lost += size
		} else if off[b] == no && on[b] == yes {
			gained += size
		}
		if on[b] == maybe {
			unknown++
		} else if on[b] == yes && unknown == 0 {
			taken = b
		}
	}
	first, last := c.directives[0], f.directiveEnd(c.directives[branches])
	if unknown == 0 {
		if taken < 0 {
			return []span{{path: c.path, start: first, end: last}}, lost, gained
		}
		from, to := inside(taken)
		return []span{{path: c.path, start: first, end: from}, {path: c.path, start: to, end: last}}, lost, gained
	}
	for b := range on {
		if from, to := inside(b); on[b] == no {
			if b > 0 {
				from = c.directives[b]
			}
			spans = append(spans, span{path: c.path, start: from, end: to})
		}
	}
	return spans, lost, gained
}

var definesRe = regexp.MustCompile(`^#\s*define\s+(\w+)`)

// offSwitches finds the macros that leave out more code than they bring in.
func (m *minimizer) offSwitches() []offSwitch {
	uses := map[string][]condition{}
	skip := map[string]bool{"defined": true}
	for _, c := range m.conditions() {
		names := map[string]bool{}
		for _, text := range c.text[:len(c.text)-1] {
			for _, name := range wordRe.FindAllString(conditionRe.FindStringSubmatch(text)[2], -1) {
				names[name] = true
			}
		}
		f := m.files[c.path]
		for name := range names {
			uses[name] = append(uses[name], c)
		}
		// An #if that protects a header, or gives a macro its usual value, is not
		// about leaving something out.
		for i := c.directives[0]; i < c.directives[len(c.directives)-1]; i++ {
			if d := definesRe.FindStringSubmatch(f.infos[i].code); d != nil && names[d[1]] {
				skip[d[1]] = true
			}
		}
	}
	var found []offSwitch
	for name, conditions := range uses {
		if skip[name] {
			continue
		}
		s := offSwitch{name: name, uses: conditions, names: map[string]bool{}}
		gained := 0
		for _, c := range conditions {
			spans, lost, more := m.settle(c, name)
			s.spans = append(s.spans, spans...)
			s.lines += lost
			gained += more
		}
		if s.lines == 0 || gained*4 > s.lines {
			continue // such as _WIN32, which swaps some code for other code
		}
		for _, sp := range s.spans {
			for _, u := range m.files[sp.path].units {
				if sp.start <= u.start && u.end <= sp.end {
					for _, defined := range u.names {
						s.names[defined] = true
					}
				}
			}
		}
		found = append(found, s)
	}
	sort.Slice(found, func(i, j int) bool { return found[i].name < found[j].name })
	return found
}

// sparingOffSwitches returns the spans that aren't part of an off switch's #if.
func (m *minimizer) sparingOffSwitches(spans []span) []span {
	type place struct {
		path string
		line int
	}
	mine := map[place]bool{}
	for _, s := range m.offSwitches() {
		for _, c := range s.uses {
			for _, at := range c.directives {
				for i := at; i < m.files[c.path].directiveEnd(at); i++ {
					mine[place{c.path, i}] = true
				}
			}
		}
	}
	var left []span
	for _, sp := range spans {
		// A span starts at a directive, or just after one.
		at := sp.start
		for at > 0 && !mine[place{sp.path, at}] && !m.files[sp.path].infos[at].directive {
			at--
		}
		if !mine[place{sp.path, at}] {
			left = append(left, sp)
		}
	}
	return left
}

// useOffSwitches turns on every off switch that doesn't change what the command
// does.
func (m *minimizer) useOffSwitches(workers []*worker, found []offSwitch) {
	if m.expired() || m.runErr != nil {
		return
	}
	var fresh []offSwitch
	// Each switch can mean building almost everything again. When there is a lot of
	// code, leave small ones until the rest is gone, and don't spend all the time here.
	total, _ := m.size(m.current)
	smallest, deadline := 1, m.deadline
	if len(found) >= 40 {
		smallest = 10
	}
	if m.opts.Level != LevelSwitches {
		smallest = max(smallest, total/1000)
		m.deadline = time.Now().Add(time.Until(deadline) / 4)
		defer func() { m.deadline = deadline }()
	}
	for _, s := range found {
		// Some of what it turns off may be gone by now.
		if _, s.lines = m.apply(m.current, candidate{spans: s.spans}); m.switchTries[s.name] < 2 && s.lines >= smallest {
			fresh = append(fresh, s)
		}
	}
	if len(fresh) == 0 {
		return
	}
	m.note("found %d off switches", len(fresh))
	for _, w := range workers {
		w.keepGoing = true // so that one failure shows every switch at fault
		defer func(w *worker) { w.keepGoing = false }(w)
	}

	used, refused := map[string]int{}, map[string]int{}
	var failed []offSwitch
	accept := func(set []offSwitch) {
		for _, s := range set {
			used[s.name] = s.lines
		}
	}
	narrow(m, workers, [][]offSwitch{fresh}, together, accept, func(set []offSwitch, output string) [][]offSwitch {
		if len(set) > 1 {
			return divide(set, output)
		}
		m.switchTries[set[0].name]++
		refused[set[0].name] = set[0].lines
		failed = append(failed, set[0])
		if os.Getenv("BOIL_VERBOSE") != "" {
			fmt.Printf("Off switch %s failed:\n%s\n", set[0].name, summarize(output))
		}
		return nil
	})
	soon := m.deadline
	m.deadline = deadline
	m.confirm()
	// Few projects build with every switch. If one only failed because something
	// it left out is still mentioned, delete the mentions as well.
	sort.Slice(failed, func(i, j int) bool { return failed[i].lines > failed[j].lines })
	m.deadline = soon
	stop := time.Now().Add(time.Until(m.deadline) / 2)
	for _, s := range failed {
		if s.lines < 20 || time.Now().After(stop) || m.runErr != nil {
			break
		}
		if m.growSwitch(workers[0], s) {
			accept([]offSwitch{s})
			delete(refused, s.name)
		}
	}
	m.deadline = deadline
	m.confirm()
	if len(used) > 0 {
		fmt.Printf("Left out what these macros turn off: %s\n", biggest(used))
	}
	if len(refused) > 0 {
		fmt.Printf("Not these, as the check or the build needs something they turn off: %s\n", biggest(refused))
	}
}

// narrow deletes as many as it can of sets, where a set that fails is split and each
// part tried again. It tries the largest side by side, then those that passed together.
// That way no trial has to be repeated because another one was kept meanwhile.
func narrow[T any](m *minimizer, workers []*worker, queue []T, spans func(T) candidate, accept func(T), split func(T, string) []T) {
	weigh := func(set T) int {
		_, lines := m.apply(m.current, spans(set))
		return lines
	}
	for len(queue) > 0 && !m.expired() && m.runErr == nil {
		weights := map[int]int{}
		order := make([]int, len(queue))
		for i := range queue {
			order[i], weights[i] = i, weigh(queue[i])
		}
		sort.SliceStable(order, func(i, j int) bool { return weights[order[i]] > weights[order[j]] })
		var sets, rest []T
		for _, i := range order {
			if weights[i] == 0 {
				accept(queue[i]) // it's gone already
			} else if len(sets) < len(workers) {
				sets = append(sets, queue[i])
			} else {
				rest = append(rest, queue[i])
			}
		}
		queue = rest
		passed, outputs := make([]bool, len(sets)), make([]string, len(sets))
		var wg sync.WaitGroup
		for i := range sets {
			wg.Add(1)
			go func(i int) {
				defer wg.Done()
				passed[i], outputs[i] = m.check(workers[i], spans(sets[i]))
			}(i)
		}
		wg.Wait()
		if m.expired() {
			break
		}
		var good []T
		var all candidate
		for i, set := range sets {
			if passed[i] {
				good = append(good, set)
				all.spans = append(all.spans, spans(set).spans...)
			} else {
				queue = append(queue, split(set, outputs[i])...)
			}
		}
		if len(good) == 1 {
			m.keep(all) // nothing else was kept since it passed
			accept(good[0])
		} else if len(good) > 1 {
			if ok, _ := m.try(workers[0], all); ok {
				for _, set := range good {
					accept(set)
				}
				continue
			}
			for _, set := range good {
				if ok, output := m.try(workers[0], spans(set)); ok {
					accept(set)
				} else {
					queue = append(queue, split(set, output)...) // not with the others
				}
			}
		}
	}
}

// check runs c without keeping it.
func (m *minimizer) check(w *worker, c candidate) (bool, string) {
	m.mu.Lock()
	next, weight := m.apply(m.current, c)
	m.trials++
	m.mu.Unlock()
	if err := w.sync(next); err != nil {
		return false, err.Error()
	}
	if w.fresh || len(c.spans) > 0 && c.spans[0].whole {
		w.clean() // what was made from a deleted file must go too
	}
	w.patient = weight > 1000 || len(c.spans) > 50 || touchesBuild(c)
	ok, output := w.run()
	m.note("trial of %d lines in %d parts: %v%s", weight, len(c.spans), ok, m.sample(c))
	return ok, output
}

// keep accepts c, which has passed already.
func (m *minimizer) keep(c candidate) {
	m.mu.Lock()
	defer m.mu.Unlock()
	m.current, _ = m.apply(m.current, c)
	m.version++
	m.accepted++
	m.pending = append(m.pending, c)
}

func together(set []offSwitch) (c candidate) {
	for _, s := range set {
		c.spans = append(c.spans, s.spans...)
	}
	return c
}

// growSwitch turns on a switch, and deletes the uses of what it leaves out as
// the build complains about them.
func (m *minimizer) growSwitch(w *worker, s offSwitch) bool {
	words := map[string]bool{}
	for _, sp := range s.spans {
		f := m.files[sp.path]
		for i := sp.start; i < sp.end; i++ {
			for _, word := range f.wordsAt(i) {
				words[word] = true
			}
		}
	}
	c := candidate{spans: s.spans}
	for round := 0; round < 8 && !m.expired(); round++ {
		ok, output := m.try(w, c)
		if ok || m.runErr != nil {
			return ok
		}
		if os.Getenv("BOIL_VERBOSE") != "" {
			fmt.Printf("Off switch %s, attempt %d:\n%s\n", s.name, round+1, summarize(output))
		}
		missing := map[string][]string{}
		for _, match := range missingRe.FindAllStringSubmatch(output, -1) {
			if name := match[1] + match[2]; words[name] {
				missing[name] = []string{s.name}
			}
		}
		_, before := m.apply(m.current, c)
		c.spans = append(append([]span{}, c.spans...), m.mentionsOf(missing)...)
		if _, after := m.apply(m.current, c); after == before {
			return false
		}
	}
	return false
}

var missingRe = regexp.MustCompile("(?:undefined reference to|unknown type name) .(\\w+)|.(\\w+).{1,3} undeclared")

// biggest lists names by how many lines each stands for, largest first.
func biggest(lines map[string]int) string {
	names := make([]string, 0, len(lines))
	for name := range lines {
		names = append(names, name)
	}
	sort.Slice(names, func(i, j int) bool {
		if lines[names[i]] != lines[names[j]] {
			return lines[names[i]] > lines[names[j]]
		}
		return names[i] < names[j]
	})
	more := ""
	if len(names) > 60 {
		more = fmt.Sprintf(" and %d more", len(names)-60)
		names = names[:60]
	}
	for i, name := range names {
		names[i] = fmt.Sprintf("%s (%d)", name, lines[name])
	}
	return strings.Join(names, ", ") + more
}

// divide splits a set of switches that failed together. If the errors name
// something that only some of them leave out, they are tried apart from the rest.
func divide(set []offSwitch, output string) [][]offSwitch {
	needed := quotedNames(output)
	var guilty, rest []offSwitch
	for _, s := range set {
		if overlaps(s.names, needed) {
			guilty = append(guilty, s)
		} else {
			rest = append(rest, s)
		}
	}
	if len(guilty) > 0 && len(rest) > 0 {
		return [][]offSwitch{rest, guilty}
	}
	half := len(set) / 2
	return [][]offSwitch{set[:half], set[half:]}
}
