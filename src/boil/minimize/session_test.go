package minimize

import (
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
