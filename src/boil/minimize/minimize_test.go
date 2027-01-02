package minimize

import (
	"os"
	"os/exec"
	"path/filepath"
	"reflect"
	"strings"
	"testing"
	"time"
)

func names(t *testing.T, code string) [][]string {
	t.Helper()
	var all [][]string
	for _, u := range segment("x.c", strings.SplitAfter(code, "\n")) {
		if len(u.names) > 0 {
			all = append(all, u.names)
		}
	}
	return all
}

func TestSegmentNames(t *testing.T) {
	cases := []struct {
		name, code string
		want       [][]string
	}{
		{"functions", "int a(void) {\n  return 1;\n}\nstatic int\nb(int x)\n{\n  return x;\n}\n", [][]string{{"a"}, {"b"}}},
		{"prototype and variable", "int a(void);\nstatic int count = 3;\n", [][]string{{"a"}, {"count"}}},
		{"multi-line macro", "#define A(x) \\\n  do { \\\n  } while (0)\nint b;\n", [][]string{{"A"}, {"b"}}},
		{"typedef struct", "typedef struct node {\n  int x;\n} node_t;\n", [][]string{{"node", "node_t"}}},
		{"enum constants", "enum color { RED, GREEN = 3 };\n", [][]string{{"color", "RED", "GREEN", "color"}}},
		{"function pointer typedef", "typedef int (*callback)(void);\n", [][]string{{"callback"}}},
		{"extern C", "extern \"C\" {\nint a(void);\nint b(void);\n}\n", [][]string{{"a"}, {"b"}}},
		{"brackets in text", "/* { ( */\nchar *a = \"{\"; // }\nint b;\n", [][]string{{"a"}, {"b"}}},
	}
	for _, c := range cases {
		if got := names(t, c.code); !reflect.DeepEqual(got, c.want) {
			t.Errorf("%s: got %v, want %v", c.name, got, c.want)
		}
	}
}

func TestNamesInLargeProjects(t *testing.T) {
	cases := map[string][]string{
		"static inline PRINTF(1) OTHER(2)\nconst char *_(const char *msg)\n{\n\treturn msg;\n}\n": {"_"},
		"static enum color pick(int x)\n{\n\treturn x;\n}\n":                                      {"pick"},
		"enum color { RED, BLUE };\n":                                                             {"color", "RED", "BLUE"},
		"#define _GNU_SOURCE 1\n":                                                                 nil,
		"DEFINE_LIST(things, { 1, 2 });\n":                                                        nil,
	}
	for code, want := range cases {
		got := names(t, code)
		if want == nil && len(got) == 0 {
			continue
		}
		if len(got) != 1 || want == nil || len(got[0]) < len(want) || !reflect.DeepEqual(got[0][:len(want)], want) {
			t.Errorf("%q: got %v, want %v", code, got, want)
		}
	}
	// A macro call without a semicolon is no part of the function after it.
	if got := names(t, "static PATH_FUNC(one, \"x\")\nstatic void two(void)\n{\n}\n"); !reflect.DeepEqual(got, [][]string{{"two"}}) {
		t.Errorf("got %v, want only two", got)
	}
	// A brace at the start of a line doesn't always end the function.
	if got := names(t, "int f(int x)\n{\n\tif (x) {\n\t\tx = 1;\n}\n\treturn x;\n}\nint g;\n"); !reflect.DeepEqual(got, [][]string{{"f"}, {"g"}}) {
		t.Errorf("got %v, want f and g", got)
	}
	// Neither is a table that starts on the line that closes its type.
	if got := names(t, "static struct {\n\tint a;\n} table[] = {\n\t{ 1 },\n\t{ 2 },\n};\n"); len(got) != 1 {
		t.Errorf("got %v, want 1 unit", got)
	}
}

func TestSegmentElseBranch(t *testing.T) {
	code := "void f() {\n  if (a) {\n    b();\n  } else {\n    c();\n  }\n}\n"
	units := segment("x.c", strings.SplitAfter(code, "\n"))
	if len(units) == 0 || len(units[0].children) != 1 {
		t.Fatalf("expected one statement in the body")
	}
	var branch *unit
	for _, u := range units[0].children[0].children {
		if u.start == 3 {
			branch = u
		}
	}
	if branch == nil || branch.end != 5 {
		t.Fatalf("the else branch should be lines 3-5, got %+v", branch)
	}
}

func TestParseCompile(t *testing.T) {
	plan, ok := parseCompile(strings.Fields("-O2 -g -DX -I inc -o app a.c b.c -L. -lm"))
	if !ok || plan.compileOnly || !reflect.DeepEqual(plan.sources, []string{"a.c", "b.c"}) ||
		!reflect.DeepEqual(plan.flags, []string{"-DX", "-I", "inc"}) {
		t.Errorf("unexpected plan: %+v %v", plan, ok)
	}
	for _, args := range []string{"-E a.c", "-c a.c b.c", "a.o -o app", "-MM -c a.c"} {
		if _, ok := parseCompile(strings.Fields(args)); ok {
			t.Errorf("%q should go to the real compiler", args)
		}
	}
}

// project creates a git repository and makes it the current directory.
func project(t *testing.T, files map[string]string) {
	t.Helper()
	dir := t.TempDir()
	for name, text := range files {
		os.MkdirAll(filepath.Dir(filepath.Join(dir, name)), 0755)
		if err := os.WriteFile(filepath.Join(dir, name), []byte(text), 0644); err != nil {
			t.Fatal(err)
		}
	}
	old, _ := os.Getwd()
	os.Chdir(dir)
	t.Cleanup(func() { os.Chdir(old) })
	for _, args := range [][]string{{"init", "-q"}, {"add", "-A"},
		{"-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "x"}} {
		if out, err := exec.Command("git", args...).CombinedOutput(); err != nil {
			t.Fatalf("git %v: %s", args, out)
		}
	}
}

func TestSameOutputProtectsBehavior(t *testing.T) {
	files := map[string]string{
		"run.sh":        "first() {\n  echo first\n}\nunused() {\n  echo unused\n}\nfirst\necho second\n",
		"unrelated.txt": "hello\n",
	}
	project(t, files)
	err := Run(Options{Command: []string{"sh", "run.sh"}, Level: LevelLines, Limit: 20 * time.Second, Jobs: 2, SameAs: "HEAD"})
	if err != nil {
		t.Fatal(err)
	}
	data, _ := os.ReadFile("run.sh")
	if strings.Contains(string(data), "unused") {
		t.Errorf("the unused function should be gone:\n%s", data)
	}
	if out, _ := exec.Command("sh", "run.sh").Output(); string(out) != "first\nsecond\n" {
		t.Errorf("output changed to %q", out)
	}
	if _, err := os.Stat("unrelated.txt"); err == nil {
		t.Error("unrelated.txt should be gone")
	}
}

func TestKeepLeavesFilesAlone(t *testing.T) {
	project(t, map[string]string{"run.sh": "true\n", "keep.txt": "a\nb\n"})
	if err := Run(Options{Command: []string{"sh", "run.sh"}, Level: LevelLines, Limit: 10 * time.Second, Jobs: 2, Keep: []string{"*.sh", "keep.txt"}}); err != nil {
		t.Fatal(err)
	}
	if data, _ := os.ReadFile("keep.txt"); string(data) != "a\nb\n" {
		t.Errorf("keep.txt changed to %q", data)
	}
}

func TestFailingCommandChangesNothing(t *testing.T) {
	project(t, map[string]string{"a.txt": "a\n"})
	if err := Run(Options{Command: []string{"false"}, Level: LevelLines, Limit: 5 * time.Second, Jobs: 1}); err == nil {
		t.Error("expected an error")
	}
	if data, _ := os.ReadFile("a.txt"); string(data) != "a\n" {
		t.Errorf("a.txt changed to %q", data)
	}
}
