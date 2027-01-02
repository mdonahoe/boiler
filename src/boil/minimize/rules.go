package minimize

import (
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"strings"
)

// makeArgsFile is where the stand-in for make writes its arguments while tracing.
const makeArgsFile = "make_args"

// readTargets returns the targets that the command asked make for. It adds an
// empty one if make chose the target itself.
func readTargets(trace string) (targets []string) {
	data, err := os.ReadFile(filepath.Join(trace, makeArgsFile))
	if err != nil {
		return nil
	}
	for _, line := range strings.Split(strings.TrimSpace(string(data)), "\n") {
		chosen := false
		for _, word := range strings.Fields(line) {
			if !strings.HasPrefix(word, "-") && !strings.Contains(word, "=") {
				targets, chosen = append(targets, word), true
			}
		}
		if !chosen {
			targets = append(targets, "")
		}
	}
	return targets
}

// rule is a part of a makefile that can only go as a whole: a rule with its
// recipe, or a variable.
type rule struct {
	sp    span
	names []string // what mentions it
	words []string // what it mentions
	live  bool
	// wide is set if the names of the files that it makes aren't written in full.
	wide bool
}

// block is a conditional in a makefile, from ifdef to endif.
type block struct {
	sp    span
	lines []span // the lines with the conditions
	rules []*rule
	outer *block
	// recipe is set if it starts within the recipe of a rule.
	recipe bool
}

var (
	assignRe    = regexp.MustCompile(`^(?:(?:export|override|private)\s+)*([\w.-]+)\s*(?:[+?!]|::?:?)?=`)
	makeIfRe    = regexp.MustCompile(`^(?:ifeq|ifneq|ifdef|ifndef)\b`)
	makeWordRe  = regexp.MustCompile(`[\w.+/%-]+`)
	makeKnownRe = regexp.MustCompile(`^(?:-?include|sinclude|export|unexport|vpath|undefine)\b|^\$`)
)

// makeRules splits the live text of a makefile into rules and blocks. It returns
// nothing for a file that it can't follow.
func (m *minimizer) makeRules(path string) (rules []*rule, blocks []*block) {
	f := m.files[path]
	type line struct {
		text     string
		from, to int
	}
	// Put together the words of each line, and lines that go on after a backslash.
	var lines []line
	text, from := "", -1
	for i, piece := range f.lines {
		if !m.alive(path, i) {
			continue
		}
		if from < 0 {
			from = i
		}
		text += piece
		if strings.HasSuffix(piece, "\n") && !strings.HasSuffix(strings.TrimRight(text, "\n"), "\\") {
			lines = append(lines, line{text, from, i + 1})
			text, from = "", -1
		}
	}
	if from >= 0 {
		lines = append(lines, line{text, from, len(f.lines)})
	}
	var open *block
	var last *rule // the rule that a recipe line belongs to
	fixed := &rule{live: true}
	rules = append(rules, fixed)
	defining := false
	for _, l := range lines {
		words := makeWordRe.FindAllString(l.text, -1)
		code := strings.TrimSpace(l.text)
		switch {
		case defining || strings.HasPrefix(code, "define "):
			defining = !strings.HasPrefix(code, "endef")
			fixed.words = append(fixed.words, words...)
			last = nil
		case code == "" || strings.HasPrefix(code, "#"):
		case makeIfRe.MatchString(code):
			open = &block{sp: span{path: path, start: l.from, end: l.to}, lines: []span{{path: path, start: l.from, end: l.to}}, outer: open}
			fixed.words = append(fixed.words, words...)
		case strings.HasPrefix(code, "else") || strings.HasPrefix(code, "endif"):
			if open == nil {
				return nil, nil
			}
			fixed.words = append(fixed.words, words...)
			open.sp.end = l.to
			open.lines = append(open.lines, span{path: path, start: l.from, end: l.to})
			if strings.HasPrefix(code, "endif") {
				blocks = append(blocks, open)
				open = open.outer
			}
		case strings.HasPrefix(l.text, "\t") && last != nil:
			last.sp.end = l.to
			last.words = append(last.words, words...)
			if open != nil && open.lines[0].start > last.sp.start {
				last.live = true // the recipe has a condition in it
				for b := open; b != nil && b.lines[0].start > last.sp.start; b = b.outer {
					b.recipe = true
				}
			}
		default:
			r := &rule{sp: span{path: path, start: l.from, end: l.to}, words: words}
			before, _, isRule := strings.Cut(code, ":")
			if match := assignRe.FindStringSubmatch(code); match != nil {
				r.names, last = []string{match[1]}, nil
			} else if !isRule || makeKnownRe.MatchString(code) && !strings.Contains(before, ")") {
				r.live, last = true, nil
			} else {
				last = r
				r.names = makeWordRe.FindAllString(before, -1)
				r.wide = strings.Contains(before, "$") || strings.Contains(code, "%")
				if strings.Contains(before, "%") {
					r.live = true
				}
				if strings.HasPrefix(before, ".") && strings.ToUpper(before) == before {
					r.live, r.words = true, nil // such as .PHONY, which doesn't need what it names
				}
			}
			rules = append(rules, r)
			for b := open; b != nil; b = b.outer {
				b.rules = append(b.rules, r)
			}
		}
	}
	if open != nil || defining {
		return nil, nil
	}
	return rules, blocks
}

// unusedRules returns the rules and variables that the targets don't lead to, and
// the conditions that are then left with nothing in them.
func (m *minimizer) unusedRules(needed map[string]bool) (unused []*rule) {
	named := map[string][]*rule{}
	var all, queue []*rule
	var blocks []*block
	words := append([]string{}, m.targets...)
	for name := range needed {
		words = append(words, name)
	}
	for _, path := range m.paths {
		f := m.files[path]
		if !isMakefile(path) || f.keep || f.lines == nil || m.current.gone[path] {
			continue
		}
		rules, inside := m.makeRules(path)
		if rules == nil {
			words = append(words, makeWordRe.FindAllString(m.render(path, m.current), -1)...)
			continue
		}
		blocks = append(blocks, inside...)
		first := true
		for _, r := range rules {
			for _, name := range r.names {
				named[name] = append(named[name], r)
			}
			if first && len(r.names) > 0 && !r.live && !assignRe.MatchString(strings.TrimSpace(strings.Join(f.lines[r.sp.start:r.sp.end], ""))) {
				r.live, first = true, false // what make builds when it isn't told
			}
			if r.live {
				queue = append(queue, r)
			}
		}
		all = append(all, rules...)
	}
	mark := func(words []string) {
		for _, word := range words {
			for _, r := range named[word] {
				if !r.live {
					r.live = true
					queue = append(queue, r)
				}
			}
		}
	}
	mark(words)
	for len(queue) > 0 {
		r := queue[len(queue)-1]
		queue = queue[:len(queue)-1]
		mark(r.words)
	}
	for _, r := range all {
		if !r.live {
			unused = append(unused, r)
		}
	}
	for _, b := range blocks {
		left := false
		for _, r := range b.rules {
			left = left || r.live
		}
		if !left {
			for _, sp := range b.lines {
				unused = append(unused, &rule{sp: sp})
			}
		}
	}
	return unused
}

// dropRules deletes what the makefiles don't need for the targets that the
// command builds.
func (m *minimizer) dropRules(workers []*worker) {
	if len(m.targets) == 0 || m.expired() || m.runErr != nil {
		return
	}
	w := workers[0]
	w.keepGoing = true
	defer func() { w.keepGoing = false }()
	for _, w := range workers {
		w.fresh = true // make doesn't build a file again when only its rule is gone
	}
	defer func() {
		for _, w := range workers {
			w.fresh = false
		}
	}()
	m.settleMakefiles(w)
	spansOf := func(rules []*rule) (c candidate) {
		for _, r := range rules {
			c.spans = append(c.spans, r.sp)
		}
		return c
	}
	needed := map[string]bool{}
	for try := 0; try < 8 && !m.expired() && m.runErr == nil; try++ {
		unused := m.unusedRules(needed)
		_, lines := m.apply(m.current, spansOf(unused))
		m.note("found %d rules and variables that no target needs, in %d lines", len(unused), lines)
		if lines == 0 {
			break
		}
		ok, output := m.try(w, spansOf(unused))
		if ok {
			continue // that may have left more with nothing to need it
		}
		m.explain("Removing makefile rules failed", output)
		before := len(needed)
		said := map[string]bool{}
		for _, line := range strings.Split(output, "\n") {
			if missingFileRe.MatchString(line) || strings.Contains(line, "***") || strings.Contains(line, "rror") {
				for _, word := range makeWordRe.FindAllString(line, -1) {
					said[word], said[filepath.Base(word)] = true, true
				}
			}
		}
		for _, r := range unused {
			for _, name := range r.names {
				if said[name] || r.wide && strings.Contains(output, "No rule to make target") {
					needed[name] = true
				}
			}
		}
		if len(needed) == before {
			narrow(m, workers, [][]*rule{unused[:len(unused)/2], unused[len(unused)/2:]}, spansOf, func([]*rule) {}, func(rules []*rule, _ string) [][]*rule {
				if _, size := m.apply(m.current, spansOf(rules)); len(rules) < 2 || size*30 < lines {
					return nil
				}
				return [][]*rule{rules[:len(rules)/2], rules[len(rules)/2:]}
			})
			break
		}
	}
	// Conditions for other systems: what they set is used, but they don't hold here.
	var blocks []*block
	for _, path := range m.paths {
		if f := m.files[path]; isMakefile(path) && !f.keep && f.lines != nil && !m.current.gone[path] {
			_, inside := m.makeRules(path)
			for _, b := range inside {
				if b.outer == nil {
					blocks = append(blocks, b)
				}
			}
		}
	}
	whole := func(blocks []*block) (c candidate) {
		for _, b := range blocks {
			c.spans = append(c.spans, b.sp)
		}
		return c
	}
	_, lines := m.apply(m.current, whole(blocks))
	m.note("found %d conditions in makefiles, around %d lines", len(blocks), lines)
	narrow(m, workers, [][]*block{blocks}, whole, func([]*block) {}, func(blocks []*block, _ string) [][]*block {
		if _, size := m.apply(m.current, whole(blocks)); len(blocks) < 2 || size*30 < lines {
			return nil
		}
		return [][]*block{blocks[:len(blocks)/2], blocks[len(blocks)/2:]}
	})
}

// settleMakefiles finds out which conditions hold, by having make itself note the
// ones that it gets to. It deletes the branches that are never taken, and the
// conditions that come out the same each time.
func (m *minimizer) settleMakefiles(w *worker) {
	if err := w.sync(m.current); err != nil {
		return
	}
	file, err := os.CreateTemp("", "boil_branches_")
	if err != nil {
		return
	}
	file.Close()
	notes := file.Name()
	defer os.Remove(notes)
	byFile := map[string][]*block{}
	for _, path := range m.paths {
		f := m.files[path]
		if !isMakefile(path) || f.keep || f.lines == nil || m.current.gone[path] {
			continue
		}
		_, blocks := m.makeRules(path)
		if len(blocks) == 0 {
			continue
		}
		marks := map[int]string{}
		mark := func(name string) string { return "$(file >>" + notes + "," + path + ":" + name + ")\n" }
		for _, b := range blocks {
			for i := 0; i+1 < len(b.lines) && !b.recipe; i++ {
				marks[b.lines[i].end-1] = mark(fmt.Sprint(b.lines[i].start))
			}
		}
		text := strings.Builder{}
		text.WriteString(mark("read"))
		for i, piece := range f.lines {
			if m.alive(path, i) {
				text.WriteString(piece)
				text.WriteString(marks[i])
			}
		}
		if os.WriteFile(filepath.Join(w.dir, path), []byte(text.String()), 0644) == nil {
			byFile[path] = blocks
		}
	}
	w.clean()
	w.patient = true
	ok, output := w.run()
	data, _ := os.ReadFile(notes)
	for path := range byFile {
		w.write(path, m.current)
	}
	if !ok {
		m.explain("Marking the conditions in makefiles failed", output)
		return
	}
	count := map[string]int{}
	for _, line := range strings.Split(string(data), "\n") {
		count[line]++
	}
	var c candidate
	settled, total := 0, 0
	for path, blocks := range byFile {
		taken := func(at int) int { return count[path+":"+fmt.Sprint(at)] }
		if count[path+":read"] == 0 {
			continue
		}
		for _, b := range blocks {
			total++
			if b.recipe || b.outer != nil && b.outer.recipe {
				continue
			}
			sum, most := 0, 0
			for _, sp := range b.lines[:len(b.lines)-1] {
				sum, most = sum+taken(sp.start), max(most, taken(sp.start))
			}
			reached := count[path+":read"]
			if b.outer != nil {
				reached = 0
				for _, sp := range b.outer.lines[:len(b.outer.lines)-1] {
					if sp.start < b.sp.start {
						reached = taken(sp.start)
					}
				}
			}
			switch {
			case sum == 0:
				c.spans = append(c.spans, b.sp)
				settled++
				continue
			case most == sum && sum == reached: // always the same one
				c.spans = append(c.spans, b.lines...)
				settled++
			}
			for i, sp := range b.lines[:len(b.lines)-1] {
				if body := (span{path: path, start: sp.end, end: b.lines[i+1].start}); taken(sp.start) == 0 && body.end > body.start {
					c.spans = append(c.spans, body)
				}
			}
		}
	}
	m.note("make always decides %d of %d conditions in the same way", settled, total)
	if len(c.spans) > 0 {
		if ok, output := m.try(w, c); !ok {
			m.explain("Settling the conditions in makefiles failed", output)
		}
	}
}
