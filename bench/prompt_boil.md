## boil
You also have {tools}/boil, which does steps 1 to 5 above for you. It tries deletions in
parallel in scratch copies, keeps those that pass the check, edits the workspace in place and
prints little. **Start with it, on the untouched project**, instead of writing your own
scripts for those steps:
```
cd {workspace}
{tools}/boil --minimize --level dead --time 2m{keep} python3 {tools}/feature_check.py --stop
```
Then run it again with `--level blocks`. The levels are:
- `dead`: files and definitions that nothing uses.
- `blocks`: also applies off switches, and deletes whatever the check never runs. This is the
  strongest step. Repeat it until it stops helping, and after every few cuts of your own.
- `lines`: also tries single statements. Slow, so leave it for the end.

When it ends, it lists the names that would free the most code if they went. For those you
don't need:
- `boil --cut NAME,NAME,...` deletes functions, types, macros or files, the statements that
  use them, and whatever only they needed. It sets aside names that break the check, and
  says why. Name everything in one go: a hundred names are fine, on the list or not.
- `boil --sweep` is for after your own edits: delete the code you don't want by hand, in as many
  files as you like, then run it. In seconds it deletes whatever your edits left unused, and
  runs the check. If your edit itself broke something, it still sweeps and shows the errors.
- `boil --need NAME,...` stops it suggesting those names, and `boil --suggest` shows the
  list again at once.

Allow each command a minute more than its `--time`. If it stops at the time limit, it keeps
what it had checked: run it again to continue. While it runs in the background you can read
code, but don't edit the workspace.
