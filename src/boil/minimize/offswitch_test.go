package minimize

import (
	"os"
	"os/exec"
	"strings"
	"testing"
	"time"
)

func TestEvaluateCondition(t *testing.T) {
	for _, c := range []struct {
		text    string
		off, on truth
	}{
		{"#ifdef NO_X", no, yes},
		{"#ifndef NO_X", yes, no},
		{"%ifndef NO_X", yes, no},
		{"#if defined(NO_X) || OTHER", maybe, yes},
		{"#if !defined NO_X && OTHER", maybe, no},
		{"#if !defined(NO_X) || OTHER", yes, maybe},
		{"#if NO_X", no, yes},
		{"#if NO_X==0", yes, no},
		{"#if (NO_X > 0) && !(defined(NO_X))", no, no},
		{"#if OTHER(NO_X)", maybe, maybe},
		{"#if NO_X ? 1 : 0", maybe, maybe},
		{"#elif defined(OTHER)", maybe, maybe},
	} {
		if off, on := evaluate(c.text, "NO_X", false), evaluate(c.text, "NO_X", true); off != c.off || on != c.on {
			t.Errorf("%s: got %v when off and %v when on, want %v and %v", c.text, off, on, c.off, c.on)
		}
	}
}

const switched = `#include <stdio.h>
#ifndef LIMIT
#define LIMIT 3
#endif
#ifdef _WIN32
int windows(void) { return 1; }
int more_windows(void) { return 2; }
int even_more_windows(void) { return 3; }
#endif
#ifndef NO_EXTRA
int extra(int x)
{
	return x * 2;
}
#else
#define extra(x) 0
#endif
#if !defined(NO_GREETING) && LIMIT
void greet(void) { puts("hi"); }
#endif
int main(int argc, char **argv)
{
	if (argc > 1)
		printf("%d\n", extra(argc));
#if defined(NO_ARGS) && defined(SOMETHING)
	puts("never");
#elif !defined(NO_ARGS)
	if (argc > 2)
		puts(argv[1]);
#endif
	greet();
	return LIMIT - 3;
}
`

func TestOffSwitches(t *testing.T) {
	if _, err := exec.LookPath("gcc"); err != nil {
		t.Skip("needs gcc")
	}
	project(t, map[string]string{"a.c": switched})
	commit := strings.TrimSpace(run(t, "git", "rev-parse", "HEAD"))
	err := Run(Options{Command: []string{"sh", "-c", "gcc -o a a.c && ./a"}, Level: LevelSwitches, Limit: time.Minute, SameAs: commit})
	if err != nil {
		t.Fatal(err)
	}
	data, _ := os.ReadFile("a.c")
	text := string(data)
	for _, gone := range []string{"x * 2", "NO_EXTRA", "argc > 2", "windows"} {
		if strings.Contains(text, gone) {
			t.Errorf("%q should be gone", gone)
		}
	}
	for _, kept := range []string{"#define extra(x) 0", "greet(void)", "#define LIMIT 3", "argc > 1"} {
		if !strings.Contains(text, kept) {
			t.Errorf("%q should be left", kept)
		}
	}
	if t.Failed() {
		t.Log(text)
	}
}

// Tools other than the compiler read such lines too, so a switch has to be
// settled in every file, not only in what the compiler reads.
func TestOffSwitchInAGrammar(t *testing.T) {
	project(t, map[string]string{
		"list.y": "%include {\n#include <stdio.h>\n}\none\n%ifndef NO_TWO\ntwo\n%endif\n%ifdef NO_THREE\n%else\nthree\n%endif\n",
		"ok.sh":  "grep -q one list.y && grep three list.y\n",
	})
	commit := strings.TrimSpace(run(t, "git", "rev-parse", "HEAD"))
	if err := Run(Options{Command: []string{"sh", "ok.sh"}, Keep: []string{"ok.sh"}, Level: LevelSwitches, Limit: time.Minute, SameAs: commit}); err != nil {
		t.Fatal(err)
	}
	data, _ := os.ReadFile("list.y")
	if text := string(data); strings.Contains(text, "two") || strings.Contains(text, "NO_TWO") || !strings.Contains(text, "three") {
		t.Errorf("want only NO_TWO turned on:\n%s", text)
	}
}

// Deleting the half of an #if that isn't compiled would leave a switch that no
// longer builds when it is turned on.
func TestDeadLevelLeavesOffSwitchesUsable(t *testing.T) {
	if _, err := exec.LookPath("gcc"); err != nil {
		t.Skip("needs gcc")
	}
	project(t, map[string]string{"a.c": switched})
	commit := strings.TrimSpace(run(t, "git", "rev-parse", "HEAD"))
	command := []string{"sh", "-c", "gcc -o a a.c && ./a"}
	if err := Run(Options{Command: command, Level: LevelDead, Limit: time.Minute, SameAs: commit}); err != nil {
		t.Fatal(err)
	}
	data, _ := os.ReadFile("a.c")
	text := string(data)
	if strings.Contains(text, "windows") || !strings.Contains(text, "#define extra(x) 0") || !strings.Contains(text, "#ifndef NO_EXTRA") {
		t.Errorf("want the Windows code gone and NO_EXTRA as it was:\n%s", text)
	}
}

// Projects rarely build with every switch, so a use that the switch forgot
// should go too.
func TestOffSwitchThatForgetsAUse(t *testing.T) {
	if _, err := exec.LookPath("gcc"); err != nil {
		t.Skip("needs gcc")
	}
	source := "#include <stdio.h>\n#ifndef NO_EXTRA\nint extra(int x)\n{\n" + strings.Repeat("\tx += x / 3;\n", 30) +
		"\treturn x;\n}\n#endif\nint main(int argc, char **argv)\n{\n\tputs(\"hi\");\n\tif (argc > 1) {\n\t\textra(argc);\n\t}\n\treturn 0;\n}\n"
	project(t, map[string]string{"a.c": source})
	commit := strings.TrimSpace(run(t, "git", "rev-parse", "HEAD"))
	if err := Run(Options{Command: []string{"sh", "-c", "gcc -o a a.c && ./a"}, Level: LevelSwitches, Limit: time.Minute, SameAs: commit}); err != nil {
		t.Fatal(err)
	}
	data, _ := os.ReadFile("a.c")
	if text := string(data); strings.Contains(text, "extra") || !strings.Contains(text, "hi") {
		t.Errorf("want extra and its use gone:\n%s", text)
	}
}
