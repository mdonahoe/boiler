package minimize

import (
	"fmt"
	"path/filepath"
	"regexp"
	"sort"
	"strings"
	"time"
)

// Sweep deletes what an edit by hand left unused: definitions, macros and
// declarations that nothing mentions, files with nothing left in them, and
// #include lines and makefile entries of files that are gone. It works this out
// from the text alone, then runs the check once to make sure. Without a command it
// uses the one of the last session.
func Sweep(opts Options) error {
	if len(opts.Command) > 0 {
		if _, err := remember(opts); err != nil {
			return err
		}
	}
	m, s, err := resume()
	if err != nil {
		return err
	}
	started := time.Now()
	m.deadline = started.Add(opts.Limit)
	cache, err := m.cacheDir()
	if err != nil {
		return err
	}
	if m.env, err = installShims(cache); err != nil {
		return err
	}
	if m.opts.SameAs != "" {
		if s.Expected == "" {
			if err := m.recordExpected(); err != nil {
				return err
			}
			s.Expected = *m.expected
			if err := s.save(); err != nil {
				return err
			}
		}
		m.expected = &s.Expected
	}
	defer m.saveOnSignal()()
	edited := m.current
	before, beforeFiles := m.size(edited)
	spans := m.orphans()
	if len(spans) == 0 {
		fmt.Println("Nothing is unused.")
		return nil
	}
	m.note("found what is unused")
	w, err := m.newWorker(edited)
	if err != nil {
		return err
	}
	defer w.close()
	w.keepGoing = true
	still := "" // why the code fails, with or without the sweep
	for {
		if err := w.sync(m.current); err != nil {
			return err
		}
		w.clean()
		w.patient = true
		ok, output := w.run()
		m.note("checked: %v", ok)
		if ok {
			break
		}
		swept := m.current
		m.current = edited
		if m.expired() {
			return fmt.Errorf("out of time, so nothing was swept. Allow more --time")
		}
		// Bring back what the errors ask for.
		known := len(m.learned)
		names := quotedNames(output)
		guilty, _ := m.newBlamer(swept, spans, m.definedIn).in(w).blame(output)
		for i := range guilty {
			for name := range m.definedIn(spans[i]) {
				names[name] = true
			}
		}
		files := m.missingFiles(swept, output)
		for _, sp := range spans {
			if sp.whole && (files[sp.path] || files[filepath.Base(sp.path)]) {
				m.learned[sp.path] = true
			}
			for name := range m.definedIn(sp) {
				if names[name] {
					m.learned[name] = true
				}
			}
		}
		if len(m.learned) > known {
			if spans = m.orphans(); len(spans) > 0 {
				continue
			}
			break
		}
		if err := w.sync(edited); err != nil {
			return err
		}
		w.clean()
		if ok, old := w.run(); !ok {
			if more := m.causedBy(spans, newErrors(old, output)); len(more) > 0 {
				return fmt.Errorf("the code already fails, and sweeping adds errors, so nothing was swept:\n  %s", strings.Join(more[:min(len(more), 10)], "\n  "))
			}
			m.current, still = swept, old
			break
		}
		// The names don't say what is needed, so find out by trying.
		m.confirmed = edited
		m.dropDead([]*worker{w})
		m.dropFiles([]*worker{w})
		break
	}
	m.mu.Lock()
	m.confirmed, m.pending = m.current, nil
	m.mu.Unlock()
	if err := m.writeBack(); err != nil {
		return err
	}
	after, afterFiles := m.size(m.current)
	fmt.Printf("Swept %d lines and %d files that nothing used: %d lines in %d files left. Checked in %.0fs.\n",
		before-after, beforeFiles-afterFiles, after, afterFiles, time.Since(started).Seconds())
	if still != "" {
		fmt.Printf("The code failed before the sweep too. Fix this:\n%s\n", summarize(still))
	}
	s.Learned = nil
	for name := range m.learned {
		s.Learned = append(s.Learned, name)
	}
	sort.Strings(s.Learned)
	return s.save()
}

// Errors that are about something that is there, or that the linker finds.
var notMissingRe = regexp.MustCompile(`undefined reference|conflicting types|too (?:many|few) arguments`)

// causedBy leaves out errors that were there before, but that the build didn't get
// to: what the linker misses but spans don't define, and calls or declarations
// that don't match.
func (m *minimizer) causedBy(spans []span, errors []string) (ours []string) {
	defined := map[string]bool{}
	for _, sp := range spans {
		for name := range m.definedIn(sp) {
			defined[name] = true
		}
	}
	for _, text := range errors {
		other := notMissingRe.MatchString(text)
		for name := range quotedNames(text) {
			other = other && !defined[name]
		}
		if !other {
			ours = append(ours, text)
		}
	}
	return ours
}

// newErrors returns the errors in after that are not in before. It leaves out line
// numbers, as they move.
func newErrors(before, after string) (more []string) {
	old := map[string]bool{}
	for _, c := range complaints(before) {
		old[lineNumberRe.ReplaceAllString(c.text, ":")] = true
	}
	for _, c := range complaints(after) {
		if key := lineNumberRe.ReplaceAllString(c.text, ":"); !old[key] {
			old[key] = true
			more = append(more, strings.TrimSpace(c.text))
		}
	}
	return more
}

var lineNumberRe = regexp.MustCompile(`:\d+(?::\d+)?:`)

var includedRe = regexp.MustCompile(`^\s*#\s*include\s*"([^"]+)"`)

// orphans applies every deletion that follows from the text to m.current, and
// returns them.
func (m *minimizer) orphans() (all []span) {
	drop := func(spans []span) bool {
		next, weight := m.apply(m.current, candidate{spans: spans})
		if weight == 0 && len(spans) > 0 && !spans[0].whole {
			return false
		}
		m.current = next
		all = append(all, spans...)
		return len(spans) > 0
	}
	// Files that were deleted by hand.
	for _, path := range m.missing {
		spans := append(m.mentions(path), m.includesOf(path)...)
		m.current, _ = m.apply(m.current, candidate{spans: spans})
		all = append(all, spans...)
	}
	for {
		changed := drop(m.deadUnits(m.learned))
		var files []span
		for _, path := range m.emptyFiles() {
			if !m.learned[path] {
				files = append(files, m.wholeFile(path).spans...)
			}
		}
		if len(files) > 0 && drop(files) {
			changed = true
		}
		if !changed {
			return all
		}
	}
}

// includesOf returns the lines that include a file that is gone.
func (m *minimizer) includesOf(path string) (found []span) {
	for _, other := range m.paths {
		f := m.files[other]
		if f.keep || !isC(other) || m.current.gone[other] {
			continue
		}
		for i, line := range f.lines {
			if match := includedRe.FindStringSubmatch(line); match != nil && m.alive(other, i) &&
				(filepath.Join(filepath.Dir(other), match[1]) == path || strings.HasSuffix(path, "/"+match[1]) || path == match[1]) {
				found = append(found, span{path: other, start: i, end: i + 1})
			}
		}
	}
	return found
}

// emptyFiles returns the C files with no code left in them.
func (m *minimizer) emptyFiles() (empty []string) {
	for _, path := range m.paths {
		f := m.files[path]
		if !isC(path) || f.keep || m.current.gone[path] || f.lines == nil {
			continue
		}
		left := false
		for i, info := range f.infos {
			if m.alive(path, i) && info.code != "" && !(info.directive && harmlessRe.MatchString(info.code)) {
				left = true
				break
			}
		}
		if !left {
			empty = append(empty, path)
		}
	}
	return empty
}
