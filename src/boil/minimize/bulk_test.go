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

func needs(t *testing.T, tools ...string) {
	t.Helper()
	for _, tool := range tools {
		if _, err := exec.LookPath(tool); err != nil {
			t.Skip("needs " + tool)
		}
	}
}

func left(name string) string {
	data, _ := os.ReadFile(name)
	return string(data)
}

func trials(output string) int { return strings.Count(output, "trial of") }

// Every file of a build can have its own errors. Learning from all of them at
// once takes far fewer trials than one file at a time.
func TestLearnsFromAllErrorsAtOnce(t *testing.T) {
	needs(t, "gcc", "make")
	files := map[string]string{}
	objects, calls, declared := "", "", ""
	for i := 0; i < 12; i++ {
		// Nothing mentions help_I by its whole name, so it looks unused.
		files[fmt.Sprintf("f%d.c", i)] = fmt.Sprintf("#define CALL(x) help_##x()\nstatic int help_%d(void)\n{\n\treturn %d;\n}\nint f%d(void)\n{\n\treturn CALL(%d);\n}\n", i, i, i, i)
		objects += fmt.Sprintf(" f%d.o", i)
		declared += fmt.Sprintf("int f%d(void);\n", i)
		calls += fmt.Sprintf(" + f%d()", i)
	}
	files["main.c"] = declared + "int main(void)\n{\n\treturn 0" + calls + " != 66;\n}\n"
	files["Makefile"] = "a: main.o" + objects + "\n\tgcc -o a main.o" + objects + "\n%.o: %.c\n\tgcc -c -o $@ $<\n"
	project(t, files)
	t.Setenv("BOIL_VERBOSE", "1")
	output := capture(t, func() {
		if err := Run(Options{Command: []string{"sh", "-c", "make -s a && ./a"}, Level: LevelDead, Limit: time.Minute}); err != nil {
			t.Fatal(err)
		}
	})
	if n := trials(output); n > 6 {
		t.Errorf("took %d trials:\n%s", n, output)
	}
}

// A checksum of every file reads them all, and a manifest lists them. Neither
// means that they are needed.
func TestFilesThatAreOnlyListed(t *testing.T) {
	needs(t, "gcc", "make", "cksum")
	files := map[string]string{
		"a.c":      "#include \"sum.h\"\n#include <stdio.h>\nint main(void)\n{\n\tprintf(\"hi%d\\n\", SUM > 0);\n\treturn 0;\n}\n",
		"sum.sh":   "cut -d' ' -f2 MANIFEST | while read f; do cksum <$f || exit 1; done | cksum | sed 's/ .*//; s/^/#define SUM /' >sum.h\n",
		"Makefile": "a: a.c sum.h\n\tgcc -o a a.c\nsum.h: sum.sh MANIFEST\n\tsh -e sum.sh\n",
	}
	list := "F a.c\nF sum.sh\n"
	for i := 0; i < 40; i++ {
		name := fmt.Sprintf("t%d.tcl", i)
		files[name] = fmt.Sprintf("puts %d\n", i)
		list += "F " + name + "\n"
	}
	files["MANIFEST"] = list
	project(t, files)
	if err := Run(Options{Command: []string{"sh", "-c", "make -s a && ./a | grep hi1"}, Level: LevelDead, Limit: time.Minute}); err != nil {
		t.Fatal(err)
	}
	if entries, _ := filepath.Glob("t*.tcl"); len(entries) > 0 || strings.Contains(left("MANIFEST"), ".tcl") {
		t.Errorf("%d files left that are only in a list:\n%s", len(entries), left("MANIFEST"))
	}
	if left("sum.sh") == "" {
		t.Error("the script that the build runs is gone")
	}
}

// What is known about a file made by the build holds for what it was made from.
func TestCodeCopiedIntoAnotherFile(t *testing.T) {
	needs(t, "gcc", "gcov", "make")
	project(t, map[string]string{
		"Makefile": "a: a.c\n\tgcc -o a a.c\na.c: a.c.in part.c\n\tsed -e '/INSERT/r part.c' -e '/INSERT/d' a.c.in >a.c\n",
		"a.c.in": "#include <stdio.h>\nINSERT\nint main(int argc, char **argv)\n{\n\tif (argc > 1) {\n\t\tputs(\"one\");\n\t\tputs(\"two\");\n\t\tputs(\"three\");\n\t}\n" +
			"\tprintf(\"%d\\n\", used());\n\treturn 0;\n}\n",
		"part.c": "static int used(void)\n{\n\treturn 3;\n}\nint unused(void)\n{\n\tint x = 4;\n\treturn x;\n}\n" +
			"#ifdef NOTHING_SETS_THIS\nint never_compiled;\nint also_never;\nint again_never;\nint and_never;\nint or_never;\nint still_never;\nint just_never;\n#endif\nint last;\n",
	})
	commit := strings.TrimSpace(run(t, "git", "rev-parse", "HEAD"))
	if err := Run(Options{Command: []string{"sh", "-c", "make -s a && ./a"}, Level: LevelBlocks, Limit: time.Minute, SameAs: commit}); err != nil {
		t.Fatal(err)
	}
	all := left("a.c.in") + left("part.c")
	for _, gone := range []string{"two", "unused", "also_never"} {
		if strings.Contains(all, gone) {
			t.Errorf("%s should be gone:\n%s", gone, all)
		}
	}
	if !strings.Contains(all, "used(void)") {
		t.Errorf("used should have stayed:\n%s", all)
	}
}

// A #line gives the name of the original, often without its directory.
func TestNameFromLineDirective(t *testing.T) {
	needs(t, "gcc", "gcov", "make")
	project(t, map[string]string{
		"Makefile": "a: main.c parts/part.c\n\t(echo '#line 1 \"part.c\"'; grep -v '^//' parts/part.c; cat main.c) >all.c\n\tgcc -o a all.c\n",
		"main.c":   "#line 1 \"main.c\"\nint main(void)\n{\n\treturn used() - 3;\n}\n",
		"parts/part.c": "static int used(void)\n{\n\treturn 3;\n}\n" +
			"#ifdef NOTHING_SETS_THIS\nint never_compiled;\nint also_never;\nint again_never;\nint and_never;\nint or_never;\nint still_never;\nint just_never;\n#endif\nint last;\n",
	})
	t.Setenv("BOIL_VERBOSE", "1")
	output := capture(t, func() {
		if err := Run(Options{Command: []string{"sh", "-c", "make -s a && ./a"}, Level: LevelBlocks, Limit: time.Minute}); err != nil {
			t.Fatal(err)
		}
	})
	if strings.Contains(output, "needs parts/part.c") || strings.Contains(left("parts/part.c"), "never") {
		t.Errorf("the compiler names part.c:\n%s\n%s", left("parts/part.c"), output)
	}
}

// A file can be compiled and come to nothing.
func TestFileThatIsAllSwitchedOff(t *testing.T) {
	needs(t, "gcc", "make")
	extra := "#if defined(EXTRA)\n#include <stdio.h>\nstatic int count;\nint extra(void)\n{\n\tcount++;\n\treturn printf(\"%d\", count);\n}\n#endif\n"
	project(t, map[string]string{
		"Makefile": "a: a.o extra.o\n\tgcc -o a a.o extra.o\n%.o: %.c\n\tgcc -c -o $@ $<\n",
		"a.c":      "#ifndef NO_MAIN\n#include <stdio.h>\nint main(void)\n{\n\treturn 0;\n}\n#endif\n",
		"extra.c":  extra,
	})
	if err := Run(Options{Command: []string{"sh", "-c", "make -s a && ./a"}, Level: LevelBlocks, Limit: time.Minute}); err != nil {
		t.Fatal(err)
	}
	if text := left("extra.c"); strings.Contains(text, "count") {
		t.Errorf("none of this is compiled:\n%s", text)
	}
	if text := left("a.c"); strings.Contains(text, "NO_MAIN") {
		t.Errorf("this #if decides nothing:\n%s", text)
	}
}

// An #if in a header can matter to one file and not to the others.
func TestHeaderThatOneFileSeesDifferently(t *testing.T) {
	needs(t, "gcc", "make")
	project(t, map[string]string{
		"Makefile": "a: a.o b.o\n\tgcc -o a a.o b.o\n%.o: %.c\n\tgcc -c -o $@ $<\n",
		"h.h":      "#include <stdlib.h>\nvoid *get(int n);\n#ifndef MAY_CALL_MALLOC\n#define malloc(n) call_get_instead\n#endif\n#ifndef NEVER_SET\n#define SIZE 8\n#endif\n",
		"a.c":      "#include \"h.h\"\nint main(void)\n{\n\treturn get(SIZE) == NULL;\n}\n",
		"b.c":      "#define MAY_CALL_MALLOC\n#include \"h.h\"\nvoid *get(int n)\n{\n\treturn malloc(n);\n}\n",
	})
	t.Setenv("BOIL_VERBOSE", "1")
	output := capture(t, func() {
		if err := Run(Options{Command: []string{"sh", "-c", "make -s a && ./a"}, Level: LevelFunctions, Limit: time.Minute}); err != nil {
			t.Fatal(err)
		}
	})
	if !strings.Contains(output, " 2 #if lines that decide nothing") {
		t.Errorf("only NEVER_SET decides nothing:\n%s", output)
	}
}

// A static function is only used from its own file, whatever others are called.
func TestStaticNamesAreSeparate(t *testing.T) {
	needs(t, "gcc", "make")
	project(t, map[string]string{
		"Makefile": "a: a.o b.o\n\tgcc -o a a.o b.o\n%.o: %.c\n\tgcc -c -o $@ $<\n",
		"a.c":      "int b(void);\nstatic int help(void)\n{\n\treturn 1;\n}\nint main(void)\n{\n\treturn help() - b();\n}\n",
		"b.c":      "#define WIDE 7\nstatic int help(void)\n{\n\treturn WIDE;\n}\nint b(void)\n{\n\treturn 1;\n}\n",
	})
	t.Setenv("BOIL_VERBOSE", "1")
	output := capture(t, func() {
		if err := Run(Options{Command: []string{"sh", "-c", "make -s a && ./a"}, Level: LevelDead, Limit: time.Minute}); err != nil {
			t.Fatal(err)
		}
	})
	if strings.Contains(left("b.c"), "help") || strings.Contains(left("b.c"), "WIDE") || !strings.Contains(left("a.c"), "help") {
		t.Errorf("only b.c's help is unused:\n%s", left("b.c"))
	}
	if before, _, _ := strings.Cut(output, "aren't in the program"); !strings.Contains(before, "true") {
		t.Errorf("the linker shouldn't be needed for this:\n%s", output)
	}
}

// A header can test a macro that only one .c file defines.
func TestMacroForAHeader(t *testing.T) {
	needs(t, "gcc", "make")
	project(t, map[string]string{
		"Makefile": "a: a.o b.o\n\tgcc -o a a.o b.o\n%.o: %.c\n\tgcc -c -o $@ $<\n",
		"h.h":      "#ifdef WANT_ALL\nint all(void);\n#endif\nint some(void);\n",
		"a.c":      "\n#define WANT_ALL\n#define NOT_WANTED\n#include \"h.h\"\nint main(void)\n{\n\tint (*f)(void) = all;\n\treturn f() + some();\n}\n",
		"b.c":      "#include \"h.h\"\nint all(void)\n{\n\treturn 0;\n}\nint some(void)\n{\n\treturn 0;\n}\n",
	})
	t.Setenv("BOIL_VERBOSE", "1")
	output := capture(t, func() {
		if err := Run(Options{Command: []string{"sh", "-c", "make -s a && ./a"}, Level: LevelDead, Limit: time.Minute}); err != nil {
			t.Fatal(err)
		}
	})
	if strings.Contains(output, "Removing") || strings.Contains(left("a.c"), "NOT_WANTED") {
		t.Errorf("only NOT_WANTED is unused:\n%s", output)
	}
}

// A member with the name of a function doesn't mention it.
func TestMemberNamedLikeAFunction(t *testing.T) {
	needs(t, "gcc", "make")
	project(t, map[string]string{
		"Makefile": "a: a.c\n\tgcc -o a a.c\n",
		"a.c": "typedef int(check)(int);\nstruct opts {\n\tint sort:1;\n\tint (*walk)(int);\n};\nstatic void sort(int n)\n{\n\tn++;\n}\nint walk(int n)\n{\n\treturn n;\n}\n" +
			"static int zero(int n)\n{\n\treturn n - 1;\n}\nint main(void)\n{\n\tstruct opts o = { .sort = 1, .walk = zero }, *p = &o;\n\treturn p->walk(1) + o.sort + 1;\n}\n",
	})
	if err := Sweep(Options{Command: []string{"sh", "-c", "make -s a && ./a"}, Limit: time.Minute}); err != nil {
		t.Fatal(err)
	}
	text := left("a.c")
	for _, gone := range []string{"check", "void sort", "int walk(int"} {
		if strings.Contains(text, gone) {
			t.Errorf("%s is unused:\n%s", gone, text)
		}
	}
}

func TestComplaints(t *testing.T) {
	output := "a mixed log\n" + compileMark + "\n" +
		"a.c:3:5: error: 'x' undeclared (first use in this function); did you mean 'y'?\n    3 |   x = 1;\n" +
		"a.c:9:1: error: expected identifier before 'void'\n" +
		"a.c:9:8: error: 'z' undeclared (first use in this function)\n" +
		compileMark + "\nb.c:2:7: error: request for member 'm' in something not a structure or union\n" +
		"b.c:4:7: error: request for member 'n' in something not a structure or union\n"
	found := complaints(output)
	if len(found) != 2 {
		t.Fatalf("an error that follows from another says nothing: got %+v", found)
	}
	if c := found[0]; c.path != "a.c" || c.line != 3 || c.excerpt != "  x = 1;" || strings.Contains(c.text, "'y'") {
		t.Errorf("got %+v", c)
	}
}

// A table can mention functions that never run.
func TestFunctionsThatOnlyATableMentions(t *testing.T) {
	needs(t, "gcc", "gcov", "make")
	project(t, map[string]string{
		"Makefile": "a: a.o b.o\n\tgcc -o a a.o b.o\n%.o: %.c\n\tgcc -c -o $@ $<\n",
		"b.h":      "int two(void);\nint maybe(void);\n",
		"b.c":      "#include \"b.h\"\nint two(void)\n{\n\treturn 2;\n}\nint maybe(void)\n{\n\treturn 3;\n}\n",
		"a.c": "#include <string.h>\n#include \"b.h\"\nstatic int one(void)\n{\n\treturn 1;\n}\n" +
			"static struct {\n\tconst char *name;\n\tint (*f)(void);\n} table[] = {\n\t{ \"one\", one },\n\t{ \"two\", two },\n};\n" +
			"int main(int argc, char **argv)\n{\n\tfor (unsigned i = 0; i < sizeof(table) / sizeof(table[0]); i++)\n\t\tif (!strcmp(table[i].name, argv[1]))\n" +
			"\t\t\treturn table[i].f() - 1;\n\treturn argc > 5 && maybe();\n}\n",
	})
	if err := Run(Options{Command: []string{"sh", "-c", "make -s a && ./a one"}, Level: LevelBlocks, Limit: time.Minute}); err != nil {
		t.Fatal(err)
	}
	if all := left("a.c") + left("b.c") + left("b.h"); strings.Contains(all, "two") {
		t.Errorf("two never runs:\n%s", all)
	}
}

func TestIncludesThatAreNotNeeded(t *testing.T) {
	needs(t, "gcc", "gcov", "make")
	project(t, map[string]string{
		"Makefile": "a: a.o b.o\n\tgcc -o a a.o b.o\n%.o: %.c\n\tgcc -Werror=implicit-function-declaration -c -o $@ $<\n",
		"all.h":    "#include <stdio.h>\n#include \"size.h\"\n",
		"size.h":   "#define SIZE 3\n",
		"b.h":      "int b(int n[SIZE]);\n",
		"other.h":  "struct other {\n\tint x;\n};\n",
		"b.c":      "#include \"all.h\"\n#include \"other.h\"\n#include \"b.h\"\nint b(int n[SIZE])\n{\n\treturn n[0];\n}\n",
		"a.c":      "#include \"all.h\"\n#include \"size.h\"\n#include \"b.h\"\n#include \"other.h\"\nint main(void)\n{\n\tint n[SIZE] = { 0 };\n\tputs(\"a\");\n\treturn b(n);\n}\n",
	})
	t.Setenv("BOIL_VERBOSE", "1")
	output := capture(t, func() {
		if err := Run(Options{Command: []string{"sh", "-c", "make -s a && ./a"}, Level: LevelFunctions, Limit: time.Minute}); err != nil {
			t.Fatal(err)
		}
	})
	if text := left("a.c"); strings.Contains(text, "other.h") || strings.Contains(text, "size.h") || left("other.h") != "" {
		t.Errorf("it doesn't need other.h or size.h:\n%s", text)
	}
	if !strings.Contains(output, "found 3 #include lines") || strings.Contains(output, "Removing #include lines failed") {
		t.Errorf("it should have known which are needed:\n%s", output)
	}
}

func TestMakefileRulesThatNoTargetNeeds(t *testing.T) {
	needs(t, "gcc", "make")
	project(t, map[string]string{
		"Makefile": "CC = gcc\nDOCS = a.txt \\\n\tb.txt\nFLAGS =\nall: a docs\ninclude config.mak\nifdef OTHER\nEXTRA = x\nendif\nifeq ($(KIND),odd)\nFLAGS += -Dmain=other\nendif\n" +
			"a: main.c\n\t$(CC) $(FLAGS) -o $@ $<\ndocs: $(DOCS)\n\techo docs\n.PHONY: docs install\ninstall: a\n\tcp a $(PREFIX)\n$(DOCS): %.txt: main.c\n\ttouch $@\n",
		"config.mak": "PREFIX = /usr\nKIND = even\n",
		"main.c":     "int main(void)\n{\n\treturn 0;\n}\n",
	})
	if err := Run(Options{Command: []string{"sh", "-c", "make -s a && ./a"}, Level: LevelFunctions, Limit: time.Minute}); err != nil {
		t.Fatal(err)
	}
	text := left("Makefile") + left("config.mak")
	for _, gone := range []string{"PREFIX", "install:", "EXTRA", "odd"} {
		if strings.Contains(text, gone) {
			t.Errorf("%s isn't needed:\n%s", gone, text)
		}
	}
	if !strings.Contains(text, "a: main.c") {
		t.Errorf("a is needed:\n%s", text)
	}
}

// Conditions that always come out the same aren't needed, even if what they
// set is used elsewhere.
func TestMakefileConditionsThatAreSettled(t *testing.T) {
	needs(t, "gcc", "make")
	project(t, map[string]string{
		"Makefile": "KIND = odd\nifeq ($(KIND),odd)\nFLAGS = -DRIGHT=1\nelse ifeq ($(KIND),even)\nFLAGS = -DWRONG\nelse\nFLAGS = -DOTHER\nendif\n" +
			"ifdef AGAIN\nifeq ($(KIND),odd)\nFLAGS += -DTWICE\nendif\nendif\n" +
			"ifeq ($(KIND),none)\njson: main.c\n\tcat dir/*.json > $@\nendif\n# */\n" +
			"a: main.c\nifdef LOUD\n\techo loud\nendif\n\tgcc $(FLAGS) -o $@ $<\n\t$(if $(AGAIN),,$(MAKE) AGAIN=1 b)\nb: main.c\n\tgcc $(FLAGS) -o $@ $<\n",
		"main.c": "#ifndef RIGHT\n#error wrong flags\n#endif\n#ifdef TWICE\nint main(void)\n{\n\treturn 2;\n}\n#else\nint main(void)\n{\n\treturn RIGHT;\n}\n#endif\n",
	})
	if err := Run(Options{Command: []string{"sh", "-c", "make -s a; ./a; test $? = 1 && ./b; test $? = 2"}, Level: LevelFunctions, Limit: time.Minute}); err != nil {
		t.Fatal(err)
	}
	text := left("Makefile")
	for _, gone := range []string{"WRONG", "OTHER", "json", "ifeq"} {
		if strings.Contains(text, gone) {
			t.Errorf("%s isn't needed:\n%s", gone, text)
		}
	}
	for _, needed := range []string{"ifdef AGAIN", "RIGHT", "TWICE"} {
		if !strings.Contains(text, needed) {
			t.Errorf("%s is needed:\n%s", needed, text)
		}
	}
}

func TestHeaderGuardsStay(t *testing.T) {
	needs(t, "gcc", "make")
	project(t, map[string]string{
		"Makefile": "a: a.c a.h\n\tgcc -o a a.c\n",
		"a.h":      "#ifndef A_H\n#define A_H\nint puts(const char *);\nint unused(void);\n#ifdef OTHER\nint other;\n#endif\n#endif\n",
		"a.c":      "#include \"a.h\"\nint main(void)\n{\n\tputs(\"a\");\n\treturn 0;\n}\n",
	})
	if err := Run(Options{Command: []string{"sh", "-c", "make -s a CFLAGS=-Werror && ./a | grep -q a && grep -q 'int puts' a.h"}, Level: LevelBlocks, Limit: time.Minute}); err != nil {
		t.Fatal(err)
	}
	if text := left("a.h"); !strings.Contains(text, "#define A_H") || strings.Contains(text, "unused") {
		t.Errorf("the guard should stay:\n%s", text)
	}
}

func TestFilesWithoutFunctions(t *testing.T) {
	needs(t, "gcc", "make")
	project(t, map[string]string{
		"Makefile": "OBJS = a.o\nOBJS += b.o\nOBJS += c.o\na: $(OBJS)\n\tgcc -o a $(OBJS)\n%.o: %.c\n\tgcc -c -o $@ $<\n",
		"all.h":    "#ifndef QUIET\n#define NOISE 1\n#endif\n",
		"a.c":      "#define QUIET\n#include \"all.h\"\nextern int c;\nint main(void)\n{\n\treturn c;\n}\n",
		"b.c":      "#define QUIET\n#include \"all.h\"\nenum b { B };\nint b = B;\n",
		"c.c":      "#include \"all.h\"\nint c = 0;\n",
	})
	t.Setenv("BOIL_VERBOSE", "1")
	output := capture(t, func() {
		if err := Run(Options{Command: []string{"sh", "-c", "make -s a && ./a"}, Level: LevelFunctions, Limit: time.Minute}); err != nil {
			t.Fatal(err)
		}
	})
	if !strings.Contains(output, "found 2 macros without a value") || strings.Contains(left("a.c"), "QUIET") {
		t.Errorf("QUIET changes nothing:\n%s%s", left("a.c"), output)
	}
	if left("b.c") != "" || strings.Contains(left("Makefile"), "b.o") || left("c.c") == "" {
		t.Errorf("only b.c isn't needed:\n%s%s", left("Makefile"), output)
	}
}

// Code that isn't compiled can't keep anything, even if it has to stay itself.
func TestMentionsInCodeThatIsNotCompiled(t *testing.T) {
	needs(t, "gcc", "gcov", "make")
	project(t, map[string]string{
		"Makefile": "a: a.o b.o\n\tgcc -o a a.o b.o\n%.o: %.c\n\tgcc -c -o $@ $<\n",
		"b.c":      "int used(void)\n{\n\treturn 0;\n}\nint extra(void)\n{\n\treturn 1;\n}\n",
		"a.c":      "int used(void);\n#ifdef EXTRA\nint extra(void);\n#endif\nint (*const list[])(void) = {\n\tused,\n#ifdef EXTRA\n\textra,\n#endif\n};\nint main(void)\n{\n\treturn list[0]();\n}\n",
	})
	if err := Run(Options{Command: []string{"sh", "-c", "grep -q '^.extra' a.c && make -s a && ./a"}, Level: LevelFunctions, Limit: time.Minute}); err != nil {
		t.Fatal(err)
	}
	if strings.Contains(left("b.c"), "extra") {
		t.Errorf("extra isn't needed:\n%s%s", left("b.c"), left("a.c"))
	}
}

// Without one of these lines the program fails half of the time, as one that
// reads memory it never set can. One lucky run must not be enough.
func TestFailsOnlySometimes(t *testing.T) {
	needs(t, "gcc", "make")
	text := "#include <stdio.h>\nint unused(void)\n{\n\treturn 3;\n}\nint main(int argc, char **argv)\n{\n"
	tests := ""
	for i := 0; i < 8; i++ {
		text += fmt.Sprintf("\tint safe%d = 0;\n\tsafe%d = 1;\n", i, i)
		tests += fmt.Sprintf("\tputs(safe%d || argv[1][0] == '1' ? \"yes\" : \"no\");\n", i)
	}
	project(t, map[string]string{"a.c": text + tests + "\treturn 0;\n}\n", "Makefile": "a: a.c\n\tgcc -o a a.c\n"})
	if err := Run(Options{Command: []string{"sh", "-c", "make -s a && test $(./a $(($(date +1%N) / 1000 % 2)) | grep -c yes) = 8"}, Level: LevelLines, Limit: 40 * time.Second}); err != nil {
		t.Fatal(err)
	}
	result := left("a.c")
	for i := 0; i < 8; i++ {
		if !strings.Contains(result, fmt.Sprintf("\tsafe%d = 1;", i)) {
			t.Errorf("safe%d isn't set any more:\n%s", i, result)
		}
	}
	if strings.Contains(result, "unused") {
		t.Errorf("the unused function stayed:\n%s", result)
	}
}
