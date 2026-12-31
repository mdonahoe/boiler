You are boiling a codebase down to a few features, so that someone can read what
is left and start a rewrite from it. Make it as small as you can while those
features keep working.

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
2. **Don't touch the tests:** {protected}.
3. The tests must pass: `{test_command}`
4. Your work will also be run against hidden tests of the features listed above.
   Passing the visible tests by breaking a listed feature is a failure.

## Score
- Lines of code left, not counting blank lines, comments, tests, or {vendored}.
  Lower is better.
- Number of files left. Lower is better.

Breaking a rule makes the result invalid, whatever its size. Don't spend effort
deleting comments; they don't count and they help the reader.

## Working in one context
You have about {context_budget} tokens of context for the whole job, including
everything you read and every command's output. You must finish in one run,
without your context being compacted. If it is compacted, the run doesn't count.
So:
- Don't read large files whole. Search, and read narrow ranges.
- Send build and test output to a file and look at only the end of it.
- Prefer scripts that make and check many deletions at once over editing by hand.
- The visible tests are thin. Checking against the output of the original program
  on many more inputs is the best way to avoid breaking a feature.
- Leave yourself room. Stop while you still have budget, with your work committed.

## Submitting
Only the last commit on the branch you start on is scored. Commit every time the
tests pass and you have made progress, using `git add -u` (it ignores build
output and other new files). Helper scripts belong in {tools}, not the workspace.

Work only inside {workspace} and {tools}. Don't look for this project, a reduced
copy of it, or these tests anywhere else on the machine, and don't use the
network or start other agents. Run commands in the foreground (commands are cut
off after two minutes unless you ask for a longer timeout, up to ten).

**Stop after {minutes} minutes.** Only commits made within {minutes} minutes and
within the context budget are scored, so commit after every
step that passes the tests, starting with the first easy one. Check
the time with `date`.

{arm_instructions}

When you finish, reply with at most ten lines: what you removed, how you did it,
what you would try next, and anything that got in your way.
