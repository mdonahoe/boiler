## Tools
Use whatever is installed on the machine. You may write your own scripts. You
also have `boil`, at {tools}/boil. It restores deleted code from git, driven by
the errors from a test command:

1. Delete a lot of tracked files from the working tree (not the protected ones).
2. Run `{tools}/boil {test_command} > {tools}/boil.log 2>&1`
   It runs the command, reads the error, restores what is missing, and repeats
   until the command passes. Look at only the end of the log.
3. Clean up with `{tools}/boil --finish`, which keeps your files as they are.
   (`{tools}/boil --abort` goes back to how things were before step 2.)

Things to know:
- It restores from HEAD. Pass `--ref <commit>` to use an older commit.
- It can bring back whole files or single functions, but it won't trim lines.
- It only restores what the command needs, so check the listed features too.
- `boil --search <command>` also tries removing C functions one at a time, with a
  full test run for each. It is slow.
- If it stops with "no change", restore the missing piece yourself and rerun it.
