You are boiling a codebase down to a few features, so that someone can read what
is left and start a rewrite from it. Make it as small as you can in {minutes} minutes,
while those features keep working.

Workspace: {workspace}
It is a git repository containing the full original project.

## Features to keep
{features}

## Not needed
{not_needed}

## Rules
1. **Deletions only.** Every non-blank line you leave must be made from one line
   of the original file by deleting characters from it. Keep lines in order. Do
   not join lines, add lines, reword anything, or add, rename or move files.
   Deleting whole files, deleting lines, trimming within a line and changing
   indentation are all fine.
2. **The feature check must pass.** It is the whole specification: if it passes, the features
   count as working. You don't need to write tests or keep what it doesn't notice.

## Score
- Lines of code left, not counting blank lines, comments, or {vendored}.
  Lower is better.
- Number of files left. Lower is better.

Breaking a rule makes the result invalid, whatever its size. Don't spend effort
deleting comments; they don't count and they help the reader.

## Your checks
Run these in {workspace}:
- `python3 {tools}/feature_check.py` is the feature check. It builds the program and compares it
  with the original on {count} cases, three times each, as a broken program may fail only
  sometimes. `--clean` does that in a clean copy of the tracked files,
  as scoring does: use it before a commit. `--stop` runs each case once, stops at the first failure and
  prints less, for use in scripts.
- `python3 {tools}/deletion_check.py` checks rule 1 and prints your score: lines and files.
- `python3 {tools}/time_left.py` says how much time you have left. The other two
  also say so when they end.

Each directory in {tools}/cases is the input of one case, and {tools}/expected has what the
original did with it. Don't change anything that came in {tools}.

## Working for {minutes} minutes
Every commit is scored, and a commit made after {minutes} minutes is ignored. There is no
token limit, but what you use is measured. Use all the time if you can still make progress.
- Commit each time both checks pass and you have made progress, starting with the first
  easy step. Use `git add -u`, which ignores build output and other new files.
- To delete many files, write their names to a file, one on each line, and run
  `git rm -q --pathspec-from-file=FILE`.
- Don't read large files whole. Search, and read narrow ranges.
- Send long output to a file and look at only the end of it.
- Put your own scripts in {tools}, not in the workspace.

Work only inside {workspace} and {tools}. Don't look for this project, a reduced
copy of it, or these checks anywhere else on the machine, and don't use the
network or start other agents. Use whatever is installed. Run commands in the foreground
(they are cut off after two minutes unless you ask for a longer timeout, up to ten).

When you finish, reply with at most ten lines: what you removed, how you did it,
what you would try next, and anything that got in your way.
