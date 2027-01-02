// Main entry point for the boil command
package main

import (
	"flag"
	"fmt"
	"os"
	"strings"
	"time"

	"github.com/mdonahoe/boiler/src/boil/core"
	"github.com/mdonahoe/boiler/src/boil/handlers"
	"github.com/mdonahoe/boiler/src/boil/minimize"
)

// Version is set at build time via -ldflags
var Version = "dev"

func main() {
	if len(os.Args) > 2 && os.Args[1] == minimize.ShimFlag {
		os.Exit(minimize.ShimMain(os.Args[2:]))
	}

	// Define flags
	version := flag.Bool("version", false, "print version and exit")
	n := flag.Int("n", 0, "number of iterations")
	maxIterations := n // Alias for clarity
	ref := flag.String("ref", "HEAD", "a working commit")
	abort := flag.Bool("abort", false, "abort current boiling session and restore working directory")
	finish := flag.Bool("finish", false, "remove the boiling branch and folder but not the working directory state")
	handleError := flag.String("handle-error", "", "path to pre-existing command output for error analysis")
	check := flag.Bool("check", false, "analyze the current boil session and show status/statistics")
	legacy := flag.Bool("legacy", false, "fallback to legacy handlers if needed")
	debugIterations := flag.String("debug-iterations", "", "debug specific iterations when using --check (e.g., 3-9)")
	testDetectors := flag.String("test-detectors", "", "test all detectors on the given error file and show verbose output")
	identifyRemovable := flag.String("identify-removable", "", "identify functions that can be removed from the codebase (comma-separated files)")
	fix := flag.String("fix", "", "invoke an AI assistant to fix boiler for unfixable errors (choices: claude)")
	hard := flag.Bool("hard", false, "delete all files in the repo before starting the boiling session")
	soft := flag.Bool("soft", false, "pick a random file and clear its content before starting the boiling session")
	search := flag.Bool("search", false, "find minimal set of lines (not files) that satisfies tests")
	minimizeMode := flag.Bool("minimize", false, "delete as much code as possible while the command keeps passing")
	keep := flag.String("keep", "", "with --minimize: comma-separated files, directories or globs that must not change")
	level := flag.String("level", minimize.LevelFunctions, "with --minimize: dead, switches, functions, blocks or lines (safest to most aggressive)")
	limit := flag.Duration("time", 8*time.Minute, "with --minimize: stop after this long")
	sameAs := flag.String("same-output-as", "", "with --minimize: the command must also print exactly what it prints at this commit")
	cut := flag.String("cut", "", "after --minimize: delete these names or files, their uses, and what only they needed (comma-separated)")
	need := flag.String("need", "", "after --minimize: stop suggesting these names (comma-separated)")
	sweep := flag.Bool("sweep", false, "after an edit by hand: delete whatever the edit left unused. Give it your check command the first time")
	suggest := flag.Bool("suggest", false, "after --minimize: show which names to cut to free the most code")
	jobs := flag.Int("jobs", 0, "with --minimize: number of parallel trials (default: number of CPUs)")
	ignoreDirty := flag.Bool("ignore-dirty", false, "Allow boiling of git additions, even though they might get lost")

	// Parse flags
	flag.Parse()

	// Handle version first (before any other initialization)
	if *version {
		fmt.Printf("boil version %s\n", Version)
		os.Exit(0)
	}

	// Register pipeline handlers early (needed for --test-detectors and --handle-error)
	if err := handlers.RegisterAllHandlers(); err != nil {
		fmt.Fprintf(os.Stderr, "Error registering handlers: %v\n", err)
		os.Exit(1)
	}

	// Handle special commands
	if *abort {
		os.Exit(core.AbortBoiling())
	}

	if *finish {
		os.Exit(core.FinishBoiling())
	}

	if *check {
		if *debugIterations != "" {
			os.Exit(core.DebugIterations(*debugIterations))
		}
		os.Exit(core.BoilCheck())
	}

	if *testDetectors != "" {
		os.Exit(core.TestDetectors(*testDetectors))
	}

	if *identifyRemovable != "" {
		files := strings.Split(*identifyRemovable, ",")
		os.Exit(core.IdentifyRemovable(files))
	}

	if *fix != "" {
		if *fix != "claude" {
			fmt.Fprintf(os.Stderr, "Error: Unknown fix method '%s'\n", *fix)
			os.Exit(1)
		}
		os.Exit(core.AutoFixBoiler(flag.Args()))
	}

	// Remaining args are the command
	command := flag.Args()

	if *cut != "" || *need != "" || *suggest || *sweep {
		var err error
		cutLimit := 100 * time.Second // callers often have a time limit of two minutes
		flag.Visit(func(f *flag.Flag) {
			if f.Name == "time" {
				cutLimit = *limit
			}
		})
		switch {
		case *cut != "":
			err = minimize.Cut(strings.Split(*cut, ","), cutLimit)
		case *need != "":
			err = minimize.Need(strings.Split(*need, ","))
		case *sweep:
			options := minimize.Options{Command: command, Limit: cutLimit, SameAs: *sameAs}
			if *keep != "" {
				options.Keep = strings.Split(*keep, ",")
			}
			err = minimize.Sweep(options)
		default:
			err = minimize.Suggest()
		}
		if err != nil {
			fmt.Fprintf(os.Stderr, "Error: %v\n", err)
			os.Exit(1)
		}
		os.Exit(0)
	}

	if *minimizeMode {
		options := minimize.Options{Command: command, Level: *level, Limit: *limit, Jobs: *jobs, SameAs: *sameAs}
		if *keep != "" {
			options.Keep = strings.Split(*keep, ",")
		}
		if err := minimize.Run(options); err != nil {
			fmt.Fprintf(os.Stderr, "Error: %v\n", err)
			os.Exit(1)
		}
		os.Exit(0)
	}

	// Validate hard/soft modes
	if *hard && *soft {
		fmt.Fprintln(os.Stderr, "Error: Cannot use both --hard and --soft at the same time")
		os.Exit(1)
	}

	if (*hard || *soft || *search) && len(command) == 0 {
		fmt.Fprintln(os.Stderr, "Error: --hard, --soft, and --search require a test command (e.g., 'boil --search make test')")
		os.Exit(1)
	}

	if *hard {
		core.DeleteAllFilesHard()
	}

	if *soft {
		core.ClearRandomFileSoft()
	}

	// Set the global session
	core.NewSession("foo", *ref, 0, command)

	// Handle error mode
	if *handleError != "" {
		os.Exit(core.HandleErrorFile(*handleError, *ref))
	}

	// Main fix loop
	var success bool
	var err error

	if *search {
		success, err = core.SearchFix(command, *maxIterations, *legacy, *ignoreDirty)
	} else {
		success, err = core.Fix(command, *maxIterations, *legacy, *ignoreDirty)
	}

	if err != nil {
		fmt.Fprintf(os.Stderr, "Error: %v\n", err)
		os.Exit(1)
	}

	if !success {
		fmt.Printf("failed to fix: %s\n", strings.Join(command, " "))
		os.Exit(1)
	}

	fmt.Println("success")
	os.Exit(0)
}
