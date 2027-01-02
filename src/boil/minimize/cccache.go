package minimize

import (
	"bytes"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"sort"
	"strings"
)

// Most of the time in a trial goes on recompiling code that did not change. To
// avoid that, trials run with small stand-ins for the C compilers first in PATH.
// They reuse an object file when the preprocessed source is the same as before.

// ShimFlag is the first argument when boil is standing in for a compiler.
const ShimFlag = "--cc-shim"

const (
	cacheEnv  = "BOIL_CC_CACHE"
	errorsEnv = "BOIL_CC_ERRORS"
	exactEnv  = "BOIL_CC_EXACT" // keep -O and -g

	keepGoingEnv = "BOIL_MAKE_KEEP_GOING" // an option for make
)

// installShims writes the stand-ins and returns the environment to run with.
func installShims(dir string) ([]string, error) {
	self, err := os.Executable()
	if err != nil {
		return nil, err
	}
	bin := filepath.Join(dir, "bin")
	if err := os.MkdirAll(bin, 0755); err != nil {
		return nil, err
	}
	for _, name := range []string{"cc", "gcc", "clang", "c++", "g++", "clang++"} {
		real, err := exec.LookPath(name)
		if err != nil {
			continue
		}
		script := fmt.Sprintf("#!/bin/sh\nexec '%s' %s '%s' \"$@\"\n", self, ShimFlag, real)
		if err := os.WriteFile(filepath.Join(bin, name), []byte(script), 0755); err != nil {
			return nil, err
		}
	}
	// Makefiles name missing files in their errors. This one is a plain script
	// so that make's own job control keeps working.
	if real, err := exec.LookPath("make"); err == nil {
		script := fmt.Sprintf(`#!/bin/sh
if [ -n "$%[4]s" ]; then echo "$@" >>"$%[4]s/%[5]s"; fi
if [ -z "$%[1]s" ] || [ -n "$BOIL_IN_MAKE" ]; then exec '%[2]s' "$@"; fi
BOIL_IN_MAKE=1 '%[2]s' $%[3]s "$@" 2>>"$%[1]s"
code=$?
if [ $code != 0 ]; then
	# Make stops at the first missing file. A dry run that keeps going names them all.
	BOIL_IN_MAKE=1 '%[2]s' -k -n "$@" 2>&1 >/dev/null </dev/null | grep 'No rule to make target' >>"$%[1]s"
fi
cat "$%[1]s" >&2
exit $code
`, errorsEnv, real, keepGoingEnv, traceEnv, makeArgsFile)
		if err := os.WriteFile(filepath.Join(bin, "make"), []byte(script), 0755); err != nil {
			return nil, err
		}
	}
	var env []string
	for _, entry := range os.Environ() {
		if !strings.HasPrefix(entry, "PATH=") {
			env = append(env, entry)
		}
	}
	return append(env, "PATH="+bin+":"+os.Getenv("PATH"), cacheEnv+"="+dir), nil
}

// ShimMain stands in for the compiler at args[0] and returns its exit code.
func ShimMain(args []string) int {
	compiler, rest := args[0], args[1:]
	cache := os.Getenv(cacheEnv)
	plan, ok := parseCompile(rest)
	if trace := os.Getenv(traceEnv); trace != "" && ok {
		for _, source := range plan.sources {
			traceCompile(trace, compiler, plan.flags, source)
		}
	}
	if os.Getenv(coverEnv) != "" {
		args := append(append([]string{}, rest...), "--coverage", "-O0")
		if ok && plan.compileOnly {
			return runTool(compiler, args)
		}
		return linkLoosely(compiler, args)
	}
	if dir := os.Getenv(symbolsEnv); dir != "" {
		if code, handled := linkTraced(dir, cache, compiler, rest, plan, ok); handled {
			return code
		}
	}
	if cache == "" || !ok {
		return runTool(compiler, rest)
	}
	if plan.compileOnly {
		return compileCached(cache, compiler, plan.flags, plan.sources[0], plan.output, plan.deps)
	}
	// Compiling and linking in one step: compile each source by itself.
	tmp, err := os.MkdirTemp(cache, "link_")
	if err != nil {
		return runTool(compiler, rest)
	}
	defer os.RemoveAll(tmp)
	link := append([]string{}, rest...)
	for i, index := range plan.sourceIndexes {
		object := filepath.Join(tmp, fmt.Sprintf("%d.o", i))
		if code := compileCached(cache, compiler, plan.flags, plan.sources[i], object, dependencies{}); code != 0 {
			return code
		}
		link[index] = object
	}
	return runTool(compiler, link)
}

type compilePlan struct {
	compileOnly   bool
	output        string
	sources       []string
	sourceIndexes []int
	flags         []string // flags that affect compiling, not linking
	deps          dependencies
}

// dependencies says which makefile fragment to write next to an object, if any.
type dependencies struct {
	wanted bool
	file   string
	target string
}

// write lists the files that were read, as the compiler's -MD would. Each header
// also gets an empty rule, so that deleting one doesn't confuse make.
func (d dependencies) write(read map[string]string, source, output string) {
	if !d.wanted {
		return
	}
	file, target := d.file, d.target
	if file == "" {
		file = strings.TrimSuffix(output, filepath.Ext(output)) + ".d"
	}
	if target == "" {
		target = output
	}
	var names []string
	for name := range read {
		if name != source {
			names = append(names, name)
		}
	}
	sort.Strings(names)
	var b strings.Builder
	fmt.Fprintf(&b, "%s: %s", target, strings.Join(append([]string{source}, names...), " \\\n "))
	b.WriteString("\n")
	for _, name := range names {
		fmt.Fprintf(&b, "%s:\n", name)
	}
	os.WriteFile(file, []byte(b.String()), 0644)
}

var separateValue = map[string]bool{
	"-I": true, "-D": true, "-U": true, "-include": true, "-imacros": true,
	"-isystem": true, "-iquote": true, "-idirafter": true,
}

// parseCompile understands ordinary compile commands. Anything unusual returns
// false and goes to the real compiler untouched.
func parseCompile(args []string) (compilePlan, bool) {
	var p compilePlan
	for i := 0; i < len(args); i++ {
		arg := args[i]
		switch {
		case arg == "-c":
			p.compileOnly = true
		case arg == "-o":
			if i++; i >= len(args) {
				return p, false
			}
			p.output = args[i]
		case separateValue[arg]:
			if i+1 >= len(args) {
				return p, false
			}
			p.flags = append(p.flags, arg, args[i+1])
			i++
		case arg == "-MD" || arg == "-MMD":
			p.deps.wanted = true
		case arg == "-MP":
			// always done
		case arg == "-MF" || arg == "-MT" || arg == "-MQ":
			if i++; i >= len(args) {
				return p, false
			}
			if arg == "-MF" {
				p.deps.file = args[i]
			} else {
				p.deps.target = strings.TrimSpace(p.deps.target + " " + args[i])
			}
		case arg == "-L" || arg == "-l" || arg == "-Xlinker" || arg == "-T" || arg == "-u":
			i++
		case arg == "-E" || arg == "-S" || arg == "-" || strings.HasPrefix(arg, "-M") ||
			strings.HasPrefix(arg, "@") || strings.HasPrefix(arg, "-x") ||
			strings.HasPrefix(arg, "-X") || strings.HasPrefix(arg, "-save-temps") ||
			arg == "--coverage" || strings.HasPrefix(arg, "-fprofile"):
			return p, false
		case strings.HasPrefix(arg, "-L") || strings.HasPrefix(arg, "-l") ||
			strings.HasPrefix(arg, "-Wl,") || arg == "-shared" || arg == "-static" || arg == "-rdynamic":
			// linking only
		case arg == "-g" || arg == "-O" || (len(arg) == 3 && strings.HasPrefix(arg, "-O")):
			// Trials don't need optimized code, and it is slow to compile. This is
			// also stricter: the optimizer can hide a call to a deleted function.
			// Clean checks do use the project's own flags.
			if os.Getenv(exactEnv) != "" {
				p.flags = append(p.flags, arg)
			}
		case strings.HasPrefix(arg, "-"):
			p.flags = append(p.flags, arg)
		default:
			switch filepath.Ext(arg) {
			case ".c", ".cc", ".cpp", ".cxx":
				p.sources = append(p.sources, arg)
				p.sourceIndexes = append(p.sourceIndexes, i)
			}
		}
	}
	if len(p.sources) == 0 || (p.compileOnly && len(p.sources) != 1) {
		return p, false
	}
	if p.compileOnly && p.output == "" {
		base := filepath.Base(p.sources[0])
		p.output = strings.TrimSuffix(base, filepath.Ext(base)) + ".o"
	}
	return p, true
}

// manifest remembers which files a compile read, so that the preprocessor can be
// skipped when none of them changed.
type manifest struct {
	Files  map[string]string
	Object string
}

func hashFile(path string) string {
	data, err := os.ReadFile(path)
	if err != nil {
		return "missing"
	}
	return fmt.Sprintf("%x", sha256.Sum256(data))
}

func compileCached(cache, compiler string, flags []string, source, output string, deps dependencies) int {
	settings := fmt.Sprintf("%s\x00%s\x00%s\x00", compiler, strings.Join(flags, "\x00"), source)
	direct := filepath.Join(cache, fmt.Sprintf("%x.json", sha256.Sum256([]byte(settings+hashFile(source)))))
	if data, err := os.ReadFile(direct); err == nil {
		var recent []manifest
		json.Unmarshal(data, &recent)
		for _, m := range recent {
			same := true
			for path, hash := range m.Files {
				if hashFile(path) != hash {
					same = false
					break
				}
			}
			if same && reuse(cache, m.Object, output) {
				deps.write(m.Files, source, output)
				return 0
			}
		}
	}

	compile := append(append([]string{}, flags...), "-c", source, "-o", output)
	var text bytes.Buffer
	pre := exec.Command(compiler, append(append([]string{}, flags...), "-E", source)...)
	pre.Stdout = &text
	if pre.Run() != nil {
		return runTool(compiler, compile)
	}
	// Hash the code without line markers, so that moving code doesn't matter.
	hash := sha256.New()
	fmt.Fprintf(hash, "%s\x00%s\x00%s\x00", compiler, strings.Join(flags, "\x00"), filepath.Ext(source))
	read := map[string]string{}
	for _, line := range bytes.Split(text.Bytes(), []byte("\n")) {
		if len(line) == 0 {
			continue
		}
		if m := markerRe.FindSubmatch(line); m != nil {
			name := string(m[2])
			if _, done := read[name]; !done && !strings.HasPrefix(name, "<") && !strings.HasPrefix(name, "/usr/") {
				read[name] = hashFile(name)
			}
			continue
		}
		hash.Write(line)
		hash.Write([]byte("\n"))
	}
	object := fmt.Sprintf("%x", hash.Sum(nil))
	remember := func() {
		var recent []manifest
		if data, err := os.ReadFile(direct); err == nil {
			json.Unmarshal(data, &recent)
		}
		recent = append([]manifest{{Files: read, Object: object}}, recent...)
		if len(recent) > 8 {
			recent = recent[:8]
		}
		if data, err := json.Marshal(recent); err == nil {
			store(direct, data)
		}
	}
	if reuse(cache, object, output) {
		remember()
		deps.write(read, source, output)
		return 0
	}
	var messages bytes.Buffer
	cmd := exec.Command(compiler, compile...)
	if os.Getenv(exactEnv) == "" {
		// The source is preprocessed already, so don't do that again.
		language := "cpp-output"
		if filepath.Ext(source) != ".c" {
			language = "c++-cpp-output"
		}
		cmd = exec.Command(compiler, append(append([]string{}, flags...), "-x", language, "-c", "-", "-o", output)...)
		cmd.Stdin = bytes.NewReader(text.Bytes())
	}
	cmd.Stdout, cmd.Stderr = os.Stdout, &messages
	err := cmd.Run()
	os.Stderr.Write(messages.Bytes())
	if err != nil {
		recordError(messages.Bytes())
		return exitCode(err)
	}
	if data, err := os.ReadFile(output); err == nil {
		store(filepath.Join(cache, object+".err"), messages.Bytes())
		store(filepath.Join(cache, object+".o"), data)
		remember()
	}
	deps.write(read, source, output)
	return 0
}

// reuse copies a stored object file into place and repeats its warnings.
func reuse(cache, object, output string) bool {
	data, err := os.ReadFile(filepath.Join(cache, object+".o"))
	if err != nil {
		return false
	}
	messages, err := os.ReadFile(filepath.Join(cache, object+".err"))
	if err != nil || os.WriteFile(output, data, 0644) != nil {
		return false
	}
	os.Stderr.Write(messages)
	return true
}

// store writes a file in one step, so other trials never see half of it.
func store(path string, data []byte) {
	tmp, err := os.CreateTemp(filepath.Dir(path), "tmp_")
	if err != nil {
		return
	}
	_, err = tmp.Write(data)
	if closeErr := tmp.Close(); err != nil || closeErr != nil || os.Rename(tmp.Name(), path) != nil {
		os.Remove(tmp.Name())
	}
}

func runTool(name string, args []string) int {
	cmd := exec.Command(name, args...)
	var messages bytes.Buffer
	cmd.Stdin, cmd.Stdout, cmd.Stderr = os.Stdin, os.Stdout, io.MultiWriter(os.Stderr, &messages)
	err := cmd.Run()
	if err != nil {
		recordError(messages.Bytes())
	}
	return exitCode(err)
}

// compileMark comes before the errors of each compiler run.
const compileMark = "=== compiler errors"

func recordError(messages []byte) {
	path := os.Getenv(errorsEnv)
	if path == "" {
		return
	}
	if f, err := os.OpenFile(path, os.O_CREATE|os.O_APPEND|os.O_WRONLY, 0644); err == nil {
		f.Write(append([]byte(compileMark+"\n"), messages...)) // at once, as others may be writing
		f.Close()
	}
}

func exitCode(err error) int {
	if err == nil {
		return 0
	}
	if exit, ok := err.(*exec.ExitError); ok && exit.ExitCode() > 0 {
		return exit.ExitCode()
	}
	return 1
}

// linkLoosely links a program that is only built to be watched. Without
// optimizing, calls that can't happen are kept, and may be to functions that are
// gone already, so if it fails it tries again and lets those be missing.
func linkLoosely(compiler string, args []string) int {
	output, err := exec.Command(compiler, args...).CombinedOutput()
	if err != nil && strings.Contains(string(output), "undefined reference") {
		return runTool(compiler, append(append([]string{}, args...), "-Wl,--unresolved-symbols=ignore-all"))
	}
	if err != nil {
		return runTool(compiler, args) // for its messages
	}
	return 0
}
