package minimize

import (
	"os"
	"strings"
	"testing"
	"time"
)

func sweepProject(t *testing.T) {
	needs(t, "gcc", "make")
	project(t, map[string]string{
		"Makefile": "OBJS = a.o log.o keep.o\na: $(OBJS)\n\tgcc -o a $(OBJS)\n%.o: %.c\n\tgcc -c -o $@ $<\n",
		"a.c":      "#include \"log.h\"\n#include \"keep.h\"\nint main(void)\n{\n\tlog_it(3);\n\treturn keep();\n}\n",
		"log.h":    "#define LEVEL 2\nstruct entry {\n\tint level;\n};\nvoid log_it(int n);\n",
		"log.c":    "#include <stdio.h>\n#include \"log.h\"\nstatic void show(struct entry *e)\n{\n\tprintf(\"%d\\n\", e->level);\n}\nvoid log_it(int n)\n{\n\tstruct entry e = { n + LEVEL };\n\tshow(&e);\n}\n",
		"keep.h":   "int keep(void);\n",
		"keep.c":   "#include \"keep.h\"\nint keep(void)\n{\n\treturn 0;\n}\n",
	})
	if err := Run(Options{Command: []string{"sh", "-c", "make -s a && ./a"}, Level: LevelDead, Limit: time.Minute}); err != nil {
		t.Fatal(err)
	}
}

func TestSweepAfterAnEdit(t *testing.T) {
	sweepProject(t)
	os.WriteFile("a.c", []byte(strings.Replace(left("a.c"), "\tlog_it(3);\n", "", 1)), 0644)
	if err := Sweep(Options{Limit: time.Minute}); err != nil {
		t.Fatal(err)
	}
	if left("log.c") != "" || left("log.h") != "" || strings.Contains(left("Makefile"), "log.o") || strings.Contains(left("a.c"), "log.h") {
		t.Errorf("nothing uses log any more:\n%s\n%s\n%s", left("log.c"), left("Makefile"), left("a.c"))
	}
	if left("keep.c") == "" || left("keep.h") == "" {
		t.Error("keep is still used")
	}
}

// Only the system's headers read some macros.
func TestSweepKeepsFeatureMacros(t *testing.T) {
	needs(t, "gcc", "make")
	text := "#define _GNU_SOURCE 1\n#define MY_SOURCE 1\n#include <stdio.h>\nint main(void)\n{\n\tchar *s;\n\treturn asprintf(&s, \"a\") - 1;\n}\n"
	project(t, map[string]string{"a.c": text, "Makefile": "a: a.c\n\tgcc -Werror=implicit-function-declaration -o a a.c\n"})
	if err := Sweep(Options{Command: []string{"sh", "-c", "make -s a && ./a"}, Limit: time.Minute}); err != nil {
		t.Fatal(err)
	}
	if want := strings.Replace(text, "#define MY_SOURCE 1\n", "", 1); left("a.c") != want {
		t.Errorf("want\n%s\ngot\n%s", want, left("a.c"))
	}
}

// A header can have the name of one of the system's.
func TestSweepKeepsSystemIncludes(t *testing.T) {
	needs(t, "gcc", "make")
	project(t, map[string]string{
		"a.c":            "#include <stdio.h>\nint main(void)\n{\n\treturn puts(\"a\") < 0;\n}\n",
		"compat/stdio.h": "int unused(const char *s);\n",
		"Makefile":       "a: a.c\n\tgcc -Werror=implicit-function-declaration -o a a.c\n",
	})
	if err := Sweep(Options{Command: []string{"sh", "-c", "make -s a && ./a"}, Limit: time.Minute}); err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(left("a.c"), "stdio.h") || left("compat/stdio.h") != "" {
		t.Errorf("only the other stdio.h is unused:\n%s", left("a.c"))
	}
}

func TestSweepAfterDeletingAFile(t *testing.T) {
	sweepProject(t)
	os.WriteFile("a.c", []byte(strings.Replace(left("a.c"), "\tlog_it(3);\n", "", 1)), 0644)
	os.Remove("log.c")
	if err := Sweep(Options{Limit: time.Minute}); err != nil {
		t.Fatal(err)
	}
	if left("log.h") != "" || strings.Contains(left("Makefile"), "log.o") {
		t.Errorf("nothing uses log any more:\n%s", left("Makefile"))
	}
}

// An edit is often not finished yet. Sweeping it helps all the same.
func TestSweepAfterABrokenEdit(t *testing.T) {
	sweepProject(t)
	os.WriteFile("a.c", []byte(strings.Replace(left("a.c"), "log_it(3)", "int n = missing", 1)), 0644)
	output := capture(t, func() {
		if err := Sweep(Options{Limit: time.Minute}); err != nil {
			t.Fatal(err)
		}
	})
	if left("log.c") != "" || left("keep.c") == "" {
		t.Error("only log is unused")
	}
	if !strings.Contains(output, "missing") || !strings.Contains(output, "failed before") {
		t.Errorf("it should say what to fix:\n%s", output)
	}
}

// What only looks unused has to stay, and doesn't keep the rest.
func TestSweepBringsBackWhatIsNeeded(t *testing.T) {
	needs(t, "gcc", "make")
	project(t, map[string]string{
		"Makefile": "a: a.o\n\tgcc -o a a.o\n%.o: %.c\n\tgcc -c -o $@ $<\n",
		"a.c":      "#define CALL(x) help_##x()\nstatic int help_me(void)\n{\n\treturn 0;\n}\nstatic int other(void)\n{\n\treturn 1;\n}\nint main(void)\n{\n\tother();\n\treturn CALL(me);\n}\n",
	})
	if err := Run(Options{Command: []string{"sh", "-c", "make -s a && ./a"}, Level: LevelDead, Limit: time.Minute}); err != nil {
		t.Fatal(err)
	}
	s, _ := loadSession()
	s.Learned = nil
	s.save()
	os.WriteFile("a.c", []byte(strings.Replace(left("a.c"), "\tother();\n", "", 1)), 0644)
	if err := Sweep(Options{Limit: time.Minute}); err != nil {
		t.Fatal(err)
	}
	if text := left("a.c"); strings.Contains(text, "other") || !strings.Contains(text, "help_me") {
		t.Errorf("only other is unused:\n%s", text)
	}
}

// The build stops at the first file that fails, so the second error only comes up later.
func TestSweepWithAnErrorThatWasHidden(t *testing.T) {
	needs(t, "gcc", "make")
	project(t, map[string]string{
		"Makefile": "a: a.o b.o\n\tgcc -o a a.o b.o\n%.o: %.c a.h\n\tgcc -c -o $@ $<\n",
		"a.h":      "int b(int n);\n",
		"a.c":      "#include \"a.h\"\nstatic int unused(void)\n{\n\treturn 1;\n}\nint main(void)\n{\n\treturn b(0, 0);\n}\n",
		"b.c":      "#include \"a.h\"\nint b(int n, int m)\n{\n\treturn n + m;\n}\n",
	})
	if err := Sweep(Options{Command: []string{"sh", "-c", "make -s a && ./a"}, Limit: time.Minute}); err != nil {
		t.Fatal(err)
	}
	if text := left("a.c"); strings.Contains(text, "unused") || !strings.Contains(text, "main") {
		t.Errorf("only the unused function should go:\n%s", text)
	}
}
