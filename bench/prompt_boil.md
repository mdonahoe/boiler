## Tools
Use whatever is installed on the machine. You may write your own scripts. You
also have `boil`, at {tools}/boil. It deletes code for you: it tries deletions in
parallel in scratch copies of the workspace and keeps the ones that don't change
what a check command prints. It caches compiler output, checks results with clean
builds, and prints very little. **Start with it, on the untouched project**: it
drops unrelated files and unused code much faster than you can.

1. Write a check script, {tools}/check.sh, that builds the program, runs it on
   many varied inputs, and prints each result and exit status. boil rejects any
   deletion that changes this output, so **anything it doesn't exercise may be
   deleted**. Cover every listed feature, with odd cases and errors, and nothing
   from the "not needed" list. It must:
   - use paths relative to the current directory, and only files tracked by git
     (apart from ones it creates or keeps in {tools})
   - exit non-zero if the build fails, and print the same thing every time
   - be quick, since it runs hundreds of times. Put a `timeout` on each run.
2. Run it (at most 9 minutes at a time; ask for a long enough command timeout):
   ```
   cd {workspace}
   {tools}/boil --minimize --level dead --time 4m --same-output-as $(git rev-list --max-parents=0 HEAD) \
     --keep {keep} sh {tools}/check.sh
   ```
   It edits the workspace in place. Run the tests, then commit.
3. Run it again with a higher `--level`, committing after each:
   - `dead`: unused files, functions, types and macros. Safe and quick.
   - `functions`: also tries every other function, file and `#if` block.
   - `blocks`: also tries multi-line blocks inside functions.
   - `lines`: also tries single statements. Only as safe as your check script.
4. In between, cut what needs judgment by hand: remove the *use* of an unwanted
   feature (a call, a table entry, a branch), then rerun boil to clear out
   everything that becomes unused.

If it stops at the time limit, run it again to continue. If it rejects your check
script, it prints why. `BOIL_VERBOSE=1` shows more.
