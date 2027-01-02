## What has worked
This comes from people who did this kind of task before you.

1. **Commit something early.** In the first few minutes, delete whole directories and files
   that are plainly unrelated: documentation, tests, other platforms, extensions, language
   bindings. Then ask the linker (`-Wl,--trace`) and compiler (`-M`) which files the build
   reads, and delete the rest. Some builds read a list of every file, for instance to make a
   version number; trim that step out if it fails.
2. **Use the project's own off switches.** Many projects have macros that leave a feature
   out, such as `NO_FOO` or `OMIT_FOO`. Find those that the check can do without, then
   settle every `#if` that depends on them, for good.
3. **Delete what never runs.** Build with `--coverage`, run the program on all the cases
   (they are in {tools}/cases), and delete functions, branches and `case`s that never ran.
   Write a script for this: it is the strongest step. If a condition always goes one way,
   its `if` can go too.
4. **Delete what nothing uses.** `-ffunction-sections -fdata-sections` with
   `-Wl,--gc-sections,--print-gc-sections` lists unused functions and data, and
   `-Wunused` more. Then go for unused macros, types, struct fields and parameters.
5. **Try many deletions at once.** When a batch fails, split it in halves to find the bad
   one. Scratch copies of the workspace let you try several batches side by side.
6. **Then cut by hand, largest files first.** Look for code that runs but does nothing for
   you (assertions, tracing, statistics, locks), general machinery where one path is enough,
   and entries in tables, grammars and lists that keep alive the code they name. The build
   counts too: generators, scripts and helper programs.
7. **Repeat 3 and 4 after every few cuts**, as each cut frees more code. This cycle is what
   produced the smallest results.
8. **Shorten what is left, using its own lines.** Where a body does more than you need, cut it
   down to those of its lines that still matter, and run the deletion check after each batch. A
   new version in your own words breaks the rules, and has cost others their whole run. Don't
   spell new code from letters of unrelated lines either.
