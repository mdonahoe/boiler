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
   - be passed to boil by its absolute path, as boil runs it in scratch copies
   - be quick, since it runs hundreds of times. Put a `timeout` on each run.
2. Let it clear the bulk, then run the tests:
   ```
   cd {workspace}
   {tools}/boil --minimize --level dead --time 2m --same-output-as $(git rev-list --max-parents=0 HEAD) \
     --keep {keep} sh {tools}/check.sh
   ```
   It edits the workspace in place. This level only removes what can't be reached, so a
   simple check script is enough and you can improve it afterwards. Allow the command a minute more
   than `--time`.
3. It ends by listing the names that would free the most code if they went, and
   where they are used. You decide, going by the lists of features:
   - `boil --cut NAME,NAME,...` deletes functions, types, macros or files, the
     statements that use them, and whatever only they needed. It sets aside
     any names that break the check, says why, and goes ahead with the rest.
   - `boil --need NAME,...` stops it suggesting those names.
   - `boil --suggest` shows the list again. It is instant.

   A cut stops after 100 seconds (`--time 3m` changes that), so name everything you
   don't need in one go: a hundred names are fine. Names that aren't on the list work
   too. You rarely need to read the source.
4. When the list has nothing left to cut and your check script covers every listed
   feature, run step 2 again with `--level blocks`. It deletes whatever the check
   never runs, so gaps in the check become missing features. This is the strongest step: expect it to remove most of what is left,
   and repeat it until it stops helping. `--level lines` also tries single statements.

If it stops at the time limit, or you stop it, it keeps what it had checked. Run it
again to continue. If it rejects your check
script, it prints why. `BOIL_VERBOSE=1` shows more.
