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
