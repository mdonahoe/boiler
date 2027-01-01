# Boiling benchmark

Can an agent reduce a large project to a few features, using deletions only? And
does giving it `boil` help? The same task is run in these arms:

- `raw`: the agent and whatever it writes itself
- `boil`: the same, plus the `boil` binary and a short guide to it
- `boil_dev`: the same, plus boil's source, which the agent is asked to improve as it goes
- `guided`: `boil`, with a longer guide and `valid.py`, which checks the rules and the size

## Running it

```bash
make boil
python3 bench/bench.py setup tree-sitter raw /some/dir/raw1    # prints the prompt
# give the prompt to a fresh agent, then:
python3 bench/bench.py score tree-sitter /some/dir/raw1
python3 bench/bench.py audit /path/to/agent-transcript.jsonl
python3 bench/bench.py calls /path/to/agent-transcript.jsonl   # every command it ran
```

`history TASK DIR TRANSCRIPT` scores every commit with its time and cost, to plot size
against either. Cost is in input-token equivalents: output counts 5 times, cached reads
0.1 and cache writes 1.25. `--more` uses the task's larger set of random hidden tests.
`setup --context-budget 0` leaves out the token limit.

Read the commands too: an agent given boil may never run it.

Use a directory outside this repo, so the agent doesn't stumble on the hidden
tests or a finished `after/`. `--context-budget` and `--minutes` change the
limits in the prompt.

## Scoring

A run is **valid** if it follows the deletions-only rule (`tests/subset_rule.py`),
leaves the tests alone and passes them. Valid runs are compared on:

1. Hidden tests passed: the listed features on inputs the agent never saw
2. Lines of code left (no blanks, comments, tests or vendored code)
3. Files left
4. Cost: peak context, output tokens and time

With `score --transcript FILE --minutes N --context-budget N`, the last commit made
within both limits is scored; otherwise the last commit is. Either way, build output and helper scripts don't count.

## The context limit

The agent can't be cut off at a token count, so the limit is applied afterwards by
ignoring later commits. `audit` reads the real peak from the transcript and reports
whether the run was compacted. Discard runs that were. `audit` also lists any
commands that mention a path inside this repo (it assumes a checkout named `boiler`).

## Results

- [results-git.md](results-git.md): the fair test, on a project boil had never seen
- [results-sqlite.md](results-sqlite.md): SQLite in 15 minutes
- [results-sqlite-hour.md](results-sqlite-hour.md): SQLite in an hour
- [results-sqlite-guided.md](results-sqlite-guided.md): the same with more advice and a checker
- [results-bash.md](results-bash.md)

## Tasks

| Task | Keep only | Lines | Hidden cases | Used while changing boil? |
|---|---|---|---|---|
| `tree-sitter` | printing query matches | 73,173 | 179 | yes |
| `bash` | non-interactive scripts | 675,471 | 92 | yes |
| `jq` | `jq .` | 69,026 | 350 | yes |
| `git` | `git log --oneline` | 1,214,645 | 47 | not before [its comparison](results-git.md) |
| `sqlite` | `sqlite3d FILE "SELECT * FROM t"` | 921,112 | 151 | not before [the hour-long comparison](results-sqlite-hour.md) |

A comparison only says something fair about boil on a held-out task. Don't run boil
on one until boil is finished, and update the table once that has happened.

## Adding a task

Add `tasks/NAME.json` with the source directory (or `repository`, `tag` and `commit`,
which are downloaded to `~/.cache/boil-bench` when first needed), test command, protected files,
vendored globs, and the features to keep. `hidden_tests` is a script that takes
the original and submitted directories and prints
`{"passed": n, "total": n, "failures": []}`.

`prepare` is an optional script that edits the original first, and `add_files` puts
extra files, such as tests, into the workspace. `c_like` and `hash_like` list extra
extensions whose comments the line count should skip. See `tasks/bash.json`.

Don't use `make test` as the test command if the project has a `test/` folder:
with the Makefile deleted, make finds the folder, does nothing and succeeds.
