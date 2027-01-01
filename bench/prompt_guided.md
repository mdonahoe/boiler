## Tools
Use whatever is installed on the machine, and write your own scripts where they help.
Two tools are ready for you in {tools}:

- **`python3 {tools}/valid.py`** says in seconds whether the workspace still follows the
  rules, and its score: lines and files. With `--test` it also runs the visible tests in
  a clean copy, as scoring does. Run it before every commit, and early on any new idea.
- **`{tools}/boil`** deletes code for you. It tries deletions in parallel in scratch
  copies, keeps those that don't change what your check prints, and edits the workspace
  in place. It prints little, and keeps what it had checked if it is stopped.

## What has worked
This comes from people who did this kind of task before you.

**1. Make something legal early.** Delete what is plainly unrelated (documentation,
tests, other platforms, extensions, language bindings) in the first ten minutes, and
commit. Some builds read a list of every file, for instance to make a version number; if
one fails because files are missing, trim that step out of the build.

**2. Write a good check before deleting code that runs.** What the check doesn't
exercise, you will break, so it decides the quality of the result. Write a script,
{tools}/check.sh, that builds the program, runs it on many inputs, and prints each
result and exit status.
- Go through the listed features one by one. For each, include the plainest form (every
  option left out), the odd forms, the largest sizes, errors, and combinations.
- Make hundreds of inputs with a script, and make a fresh batch with a new random seed
  now and then. Most bugs were in cases that nobody had thought to include.
- Exercise nothing from the "not needed" list, or its code will be kept.
- Treat a crash or a time-out in the original as a bad input, and drop it.
- It must use paths relative to the current directory, and only files that git tracks or
  that are in {tools}. It must fail if the build fails, and print the same every time.
- Copies of it run side by side. If the program could lock or change its input files,
  copy them first. Broken versions can loop or eat all the memory, so put a `timeout` and
  a memory limit (`ulimit -v`) on each run. Keep the whole check under 10 seconds.

**3. Use boil for the bulk, in this order.** Commit after each step.
```
cd {workspace}
{tools}/boil --minimize --level LEVEL --time 4m --same-output-as $(git rev-list --max-parents=0 HEAD) \
  --keep {keep} sh {tools}/check.sh
```
- `dead`: files and definitions that nothing uses.
- `switches`: many projects have macros that leave a feature out, such as `NO_FOO`. This
  turns on all those that don't change the check's output. It lists those it couldn't,
  with their size: if one is for something you don't need, take what depends on it out
  of the check, or out of the code.
- `blocks`: whatever the check never runs. This is the strongest step.
- `lines`: single statements. Slow, so leave it for the end.

`boil --cut NAME,NAME,...` deletes functions, macros, types or files with every use of
them, and `boil --suggest` lists the names that would free the most. Allow a command a
minute more than `--time`.

**4. Then cut by hand what boil can't see.** Go through the largest files that are left.
- Code that runs but does nothing for you: assertions, tracing, statistics, locks.
- General machinery where the features need one case: take the one path.
- Entries in tables, grammars and lists, which keep alive the code they name.
- The build itself: generators, scripts and helper programs count too. Use the simplest
  build that the rules allow.
- Then unused macros, struct fields, parameters and variables.

Each cut frees more code, so **go back to `blocks` after every few cuts**. Repeating
this cycle is what produced the smallest results.

**5. Don't rewrite.** A short new version is tempting, but it breaks the rules, and has
cost others their whole run. Nor should you pick letters out of unrelated lines to spell
new code. What is left should read as the original with parts missing.

**6. Keep the last ten minutes for checking.** Compare with the original on a fresh, large
batch of inputs. Build once with `-fsanitize=address,undefined`, or run under valgrind, and
go through the batch. Fix what you find by putting code back.
