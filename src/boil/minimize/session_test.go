package minimize

import (
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

// The compiler stand-ins run this binary again, as they do with boil itself.
func TestMain(m *testing.M) {
	if len(os.Args) > 2 && os.Args[1] == ShimFlag {
		os.Exit(ShimMain(os.Args[2:]))
	}
	os.Exit(m.Run())
}

// capture returns what f prints.
func capture(t *testing.T, f func()) string {
	t.Helper()
	output, err := os.Create(filepath.Join(t.TempDir(), "output"))
	if err != nil {
		t.Fatal(err)
	}
	stdout := os.Stdout
	os.Stdout = output
	defer func() { os.Stdout = stdout }()
	f()
	data, _ := os.ReadFile(output.Name())
	return string(data)
}

const gnuStyle = `int
helper (int x)
{
  return x + 1;
}

int
fancy (int x)
{
  if (x)
    {
      x = helper (x);
    }
  return x;
}

int
main ()
{
  int r = 0;
  if (r)
    {
      r = fancy (r);
    }
  return r;
}
`

func TestSegmentBraceOnItsOwnLine(t *testing.T) {
	lines := strings.SplitAfter(gnuStyle, "\n")
	units := segment("a.c", lines)
	if len(units) != 3 {
		t.Fatalf("got %d units, want 3", len(units))
	}
	body := units[1].children
	if len(body) != 2 {
		t.Fatalf("fancy has %d statements, want 2", len(body))
	}
	block := strings.Join(lines[body[0].start:body[0].end], "")
	if strings.Count(block, "{") != strings.Count(block, "}") {
		t.Errorf("unbalanced statement:\n%s", block)
	}
}

func TestCutSetsAsideOnlyTheNamesThatBreakTheCheck(t *testing.T) {
	if _, err := exec.LookPath("gcc"); err != nil {
		t.Skip("needs gcc")
	}
	project(t, map[string]string{"a.c": gnuStyle})
	command := []string{"sh", "-c", "gcc -o a a.c && ./a"}
	if err := (&session{Command: command}).save(); err != nil {
		t.Fatal(err)
	}
	if err := Cut([]string{"main", "fancy", "nothing"}, time.Minute); err != nil {
		t.Fatal(err)
	}
	data, _ := os.ReadFile("a.c")
	if strings.Contains(string(data), "fancy") || !strings.Contains(string(data), "main") {
		t.Errorf("want only main left:\n%s", data)
	}
}

func TestBlocksEmptiesFunctionsThatNeverRun(t *testing.T) {
	for _, tool := range []string{"gcc", "gcov", "make"} {
		if _, err := exec.LookPath(tool); err != nil {
			t.Skip("needs " + tool)
		}
	}
	project(t, map[string]string{
		"Makefile": "a: a.o b.o\n\tgcc -o a a.o b.o\n%.o: %.c\n\tgcc -MMD -MF $*.d -c -o $@ $<\n",
		"b.c":      "int deep(int x)\n{\n\tx *= 2;\n\treturn x;\n}\n\nint rare(int x)\n{\n\tx = deep(x);\n\treturn x;\n}\n",
		"a.c": "#include <stdio.h>\nint rare(int x);\nint main(int argc, char **argv)\n{\n\tint (*f)(int) = rare;\n" +
			"\tif (argc > 1)\n\t\tprintf(\"%d\\n\", f(argc));\n\tputs(\"hi\");\n\treturn 0;\n}\n",
	})
	commit := strings.TrimSpace(run(t, "git", "rev-parse", "HEAD"))
	err := Run(Options{Command: []string{"sh", "-c", "make -s a && ./a"}, Level: LevelBlocks, Limit: time.Minute, SameAs: commit})
	if err != nil {
		t.Fatal(err)
	}
	all := ""
	for _, name := range []string{"a.c", "b.c"} {
		data, _ := os.ReadFile(name)
		all += string(data)
	}
	if strings.Contains(all, "deep") || strings.Contains(all, "argc > 1") || !strings.Contains(all, "puts") {
		t.Errorf("want only the code that prints hi:\n%s", all)
	}
}

// Optimizing can hide a call to a function that is gone. The builds that look for
// unused code don't optimize, and used to fail without a word.
func TestBlocksWhenOnlyAnOptimizedBuildLinks(t *testing.T) {
	for _, tool := range []string{"gcc", "gcov", "make"} {
		if _, err := exec.LookPath(tool); err != nil {
			t.Skip("needs " + tool)
		}
	}
	project(t, map[string]string{
		"Makefile": "a: a.o\n\tgcc -o a a.o\n%.o: %.c\n\tgcc -O1 -c -o $@ $<\n",
		"a.c": "#include <stdio.h>\nvoid gone(void);\nint main(int argc, char **argv)\n{\n\tint never = 0;\n\tif (never)\n\t\tgone();\n" +
			"\tif (argc > 1)\n\t\tputs(\"rare\");\n\tputs(\"hi\");\n\treturn 0;\n}\n",
	})
	command := []string{"sh", "-c", "make -s a && ./a"}
	commit := strings.TrimSpace(run(t, "git", "rev-parse", "HEAD"))
	if err := Run(Options{Command: command, Level: LevelBlocks, Limit: time.Minute, SameAs: commit}); err != nil {
		t.Fatal(err)
	}
	data, _ := os.ReadFile("a.c")
	if strings.Contains(string(data), "rare") || !strings.Contains(string(data), "hi") {
		t.Errorf("want only the code that prints hi:\n%s", data)
	}
}

func run(t *testing.T, name string, args ...string) string {
	t.Helper()
	out, err := exec.Command(name, args...).CombinedOutput()
	if err != nil {
		t.Fatalf("%s %v: %s", name, args, out)
	}
	return string(out)
}

func TestCutRemovesUsesAndWhatOnlyTheyNeeded(t *testing.T) {
	if _, err := exec.LookPath("gcc"); err != nil {
		t.Skip("needs gcc")
	}
	dir := t.TempDir()
	old, _ := os.Getwd()
	os.Chdir(dir)
	defer os.Chdir(old)
	os.WriteFile("a.c", []byte(gnuStyle), 0644)
	for _, args := range [][]string{{"init", "-q"}, {"add", "a.c"}} {
		if out, err := exec.Command("git", args...).CombinedOutput(); err != nil {
			t.Fatalf("git %v: %s", args, out)
		}
	}
	command := []string{"sh", "-c", "gcc -o a a.c && ./a"}
	if err := (&session{Command: command}).save(); err != nil {
		t.Fatal(err)
	}
	if err := Cut([]string{"nothing"}, time.Minute); err == nil {
		t.Error("cutting an unknown name should fail")
	}
	if err := Cut([]string{"main"}, time.Minute); err == nil {
		t.Error("cutting main should fail")
	}
	if data, _ := os.ReadFile(filepath.Join(dir, "a.c")); string(data) != gnuStyle {
		t.Error("a failed cut changed the file")
	}
	if err := Cut([]string{"fancy"}, time.Minute); err != nil {
		t.Fatal(err)
	}
	data, _ := os.ReadFile("a.c")
	if strings.Contains(string(data), "fancy") || strings.Contains(string(data), "helper") {
		t.Errorf("leftovers:\n%s", data)
	}
}

// timeout(1) puts what it runs in a process group of its own.
func TestNothingIsLeftRunning(t *testing.T) {
	for _, tool := range []string{"timeout", "pkill", "pgrep"} {
		if _, err := exec.LookPath(tool); err != nil {
			t.Skip("needs " + tool)
		}
	}
	project(t, map[string]string{"a.txt": "hi\n"})
	mark := "47.0" + strings.TrimPrefix(filepath.Base(t.TempDir()), "00") + "1357"
	w := &worker{m: &minimizer{opts: Options{Command: []string{"sh", "-c", "timeout 50 sh -c 'sleep " + mark + " & true'; true"}}, timeout: 5 * time.Second,
		deadline: time.Now().Add(time.Minute)}, dir: "."}
	if ok, output := w.runOutput(); !ok {
		t.Fatal(output)
	}
	time.Sleep(100 * time.Millisecond)
	if out, _ := exec.Command("pgrep", "-f", "sleep "+mark).Output(); len(out) > 0 {
		t.Errorf("still running: %s", out)
	}
}

// Coverage misses what a process did if it ends with _exit, so one of the functions
// that "never run" is needed. The other ones should still go in a few trials.
func TestOneNeededFunctionDoesNotHoldUpTheRest(t *testing.T) {
	for _, tool := range []string{"gcc", "gcov"} {
		if _, err := exec.LookPath(tool); err != nil {
			t.Skip("needs " + tool)
		}
	}
	var code, table strings.Builder
	for i := 0; i < 64; i++ {
		fmt.Fprintf(&code, "static int f%d(int x)\n{\n\tint y = x;\n\ty++;\n\ty *= %d;\n\tx += y;\n\ty -= x;\n\treturn y;\n}\n", i, i)
		fmt.Fprintf(&table, " f%d,", i)
	}
	project(t, map[string]string{"a.c": "#include <stdio.h>\n#include <unistd.h>\n#include <sys/wait.h>\n" + code.String() +
		"static int needed(int x)\n{\n\twrite(1, \"late\\n\", 5);\n\treturn 0;\n}\n" +
		"int (*table[])(int) = {" + table.String() + " needed };\n" +
		"int main(int argc, char **argv)\n{\n\tif (argc > 1)\n\t\ttable[argc](1);\n\tif (fork() == 0) {\n\t\ttable[64](1);\n\t\t_exit(0);\n\t}\n\twait(0);\n\tputs(\"hi\");\n\treturn 0;\n}\n"})
	// Look at the order of the trials, as all that matters here is what comes first.
	t.Setenv("BOIL_VERBOSE", "1")
	output, err := os.Create(filepath.Join(t.TempDir(), "output"))
	if err != nil {
		t.Fatal(err)
	}
	stdout := os.Stdout
	os.Stdout = output
	defer func() { os.Stdout = stdout }()
	commit := strings.TrimSpace(run(t, "git", "rev-parse", "HEAD"))
	command := []string{"sh", "-c", "gcc -o a a.c && ./a"}
	if err := Run(Options{Command: command, Level: LevelFunctions, Limit: time.Minute, SameAs: commit}); err != nil {
		t.Fatal(err)
	}
	data, _ := os.ReadFile("a.c")
	if strings.Contains(string(data), "y -= x") || !strings.Contains(string(data), "late") {
		t.Errorf("want only the function that is needed left whole:\n%s", data)
	}
	log, _ := os.ReadFile(output.Name())
	early, _, _ := strings.Cut(string(log), "aren't in the program")
	if !strings.Contains(early, "in 32 parts: true") {
		t.Errorf("most functions should go before anything else is tried:\n%s", log)
	}
}
