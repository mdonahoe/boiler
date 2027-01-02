package minimize

import "sort"

// dropStubs deletes the functions that never run but are still mentioned, such as
// those in a table, together with the lines that mention them. It leaves out a
// function if a line that ran mentions it.
func (m *minimizer) dropStubs(workers []*worker, seen sight, functions []span) {
	if m.expired() || m.runErr != nil {
		return
	}
	never := map[string]bool{}
	isStub := map[string]map[int]bool{} // where the definitions start
	for _, sp := range functions {
		if m.current.gone[sp.path] || m.weightOf(sp) == 0 {
			continue
		}
		if isStub[sp.path] == nil {
			isStub[sp.path] = map[int]bool{}
		}
		isStub[sp.path][sp.start] = true
		for name := range m.definedIn(sp) {
			never[name] = true
		}
	}
	// A name may also be that of a function that does run, in another file.
	for _, path := range m.paths {
		f := m.files[path]
		if !isC(path) || f.keep || m.current.gone[path] {
			continue
		}
		for _, u := range f.units {
			if len(u.names) > 0 && !isStub[path][u.start] && m.weightOf(m.unitSpan(path, u)) > 0 && isDefinition(f.infos[u.start:u.end]) {
				for _, name := range u.names {
					delete(never, name)
				}
			}
		}
	}
	causes := map[string][]string{}
	for name := range never {
		causes[name] = []string{name}
	}
	spans := m.mentionsOf(causes)
	needed := map[string]bool{}
	for changed := true; changed; {
		changed = false
		for _, sp := range spans {
			stays := seen.ranIn(sp) || m.used[sp.path] == ""
			for _, name := range sp.causes {
				stays = stays || needed[name]
			}
			for _, name := range sp.causes {
				if stays && !needed[name] {
					needed[name], changed = true, true
				}
			}
		}
	}
	var names []string
	for name := range never {
		if !needed[name] {
			names = append(names, name)
		}
	}
	sort.Strings(names)
	m.note("found %d functions that never run but are mentioned, %d of them by lines that run", len(never), len(needed))
	with := func(names []string) candidate {
		wanted := map[string]bool{}
		for _, name := range names {
			wanted[name] = true
		}
		var c candidate
		for _, sp := range spans {
			all := true
			for _, name := range sp.causes {
				all = all && wanted[name]
			}
			if all {
				c.spans = append(c.spans, sp)
			}
		}
		return c
	}
	w := workers[0]
	w.keepGoing = true
	defer func() { w.keepGoing = false }()
	for len(names) > 0 && !m.expired() && m.runErr == nil {
		c := with(names)
		ok, output := m.try(w, c)
		if ok {
			return
		}
		m.explain("Removing the mentions failed", output)
		accused := m.blame(w, c, output)
		var rest []string
		for _, name := range names {
			if !accused[name] {
				rest = append(rest, name)
			}
		}
		if len(rest) == len(names) {
			break
		}
		names = rest
	}
	total := len(names)
	narrow(m, workers, halves(names), with, func([]string) {}, func(names []string, _ string) [][]string {
		if len(names)*50 < total || len(names) < 2 {
			return nil
		}
		return halves(names)
	})
}

func halves(names []string) [][]string {
	if len(names) < 2 {
		return nil
	}
	return [][]string{names[:len(names)/2], names[len(names)/2:]}
}

// ranIn reports whether any line of a span ran.
func (s sight) ranIn(sp span) bool {
	for i := sp.start; i < sp.end; i++ {
		if s.ran[sp.path][i] {
			return true
		}
	}
	return false
}

// weightOf returns how many lines of code are left in a span.
func (m *minimizer) weightOf(sp span) (weight int) {
	f := m.files[sp.path]
	for i := sp.start; i < sp.end; i++ {
		if m.alive(sp.path, i) {
			weight += f.weight[i]
		}
	}
	return weight
}
