package minimize

import (
	"os"
	"os/exec"
	"strings"
	"testing"
	"time"
)

// A comment can start after one statement and end before the next. Deleting only
// the next one used to leave the comment open, which hid the rest of the file.
func TestCommentAfterCodeStaysWhole(t *testing.T) {
	if _, err := exec.LookPath("gcc"); err != nil {
		t.Skip("needs gcc")
	}
	project(t, map[string]string{"a.c": "#include <stdio.h>\n#ifndef NOTHING\n" +
		"static int used = 1;  /* this one\n                      ** is used */\n" +
		"static int unused = 2; /* but this\n                       ** is not */\n" +
		"static int also = 3;\n" +
		"int main(void)\n{\n\tprintf(\"%d%d\\n\", used, also);\n\treturn 0;\n}\n#endif /* NOTHING */\n"})
	t.Setenv("BOIL_VERBOSE", "1")
	command := []string{"sh", "-c", "gcc -o a a.c && ./a"}
	output := capture(t, func() {
		if err := Run(Options{Command: command, Level: LevelDead, Limit: time.Minute}); err != nil {
			t.Fatal(err)
		}
	})
	data, _ := os.ReadFile("a.c")
	text := string(data)
	if strings.Contains(text, "unused") || strings.Contains(text, "is not") || !strings.Contains(text, "is used */") {
		t.Errorf("want only the unused one gone, with its comment:\n%s", text)
	}
	if strings.Contains(output, "unterminated") {
		t.Errorf("no trial should break a comment:\n%s", output)
	}
}

// A macro can go on over lines that start with "if".
func TestMacroLinesAreNotConditionals(t *testing.T) {
	lines := strings.SplitAfter("#if A\n#define CHECK(x) \\\n  if (x) \\\n    fail();\n#endif\n", "\n")
	got := conditionals(scanBraces(lines, true))
	if len(got) != 1 || got[0] != [2]int{0, 5} {
		t.Errorf("got %v", got)
	}
}

func TestSegmentStatements(t *testing.T) {
	// A macro can stand alone, without a semicolon.
	code := "EXTENSION_INIT\n#include <string.h>\n#define SIZE 3\ntypedef struct a b;\n"
	if got := names(t, code); len(got) != 2 || got[0][0] != "SIZE" || got[1][0] != "b" {
		t.Errorf("got %v", got)
	}
	// A statement over several lines has no parts that could go on their own.
	code = "int f(int a)\n{\n  check( a==1\n      || a==2\n      || a==3\n  );\n  return a;\n}\n"
	body := segment("x.c", strings.SplitAfter(code, "\n"))[0].children
	if len(body) != 2 || len(body[0].children) != 0 {
		t.Errorf("want two statements with no parts, got %d: %+v", len(body), body)
	}
	// Each branch of an #if may have a block that starts in the first column.
	code = "int f(void)\n{\n#ifndef A\n{\n\tint b;\n\tb = 1;\n}\nend:\n#else\n{\n\tint c;\n}\n#endif\n\treturn 0;\n}\nint g;\n"
	if units := segment("x.c", strings.SplitAfter(code, "\n")); len(units) != 2 || units[0].end != 15 {
		t.Errorf("want f and g, got %d: %+v", len(units), *units[0])
	}
	// Nor has the condition of an else if.
	code = "int f(int a)\n{\n  if( a ){\n    b();\n    c();\n  }else if( a==1\n      && a==2\n  ){\n    d();\n  }\n  return a;\n}\n"
	lines := strings.SplitAfter(code, "\n")
	body = segment("x.c", lines)[0].children[0].children
	last := body[len(body)-1]
	if last.start != 5 || last.end != 9 || len(last.children) != 1 || last.children[0].start != 8 {
		t.Errorf("want the else if as one part with one statement, got %+v", last)
	}
}
