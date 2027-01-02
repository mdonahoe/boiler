# Boiling benchmark

Can an LLM reduce a large project to a few features, using deletions only? And does
giving it `boil` help? The same task is given to three groups:

- `control`: the task and its checks
- `advice`: the same, plus what has worked for others
- `boil`: the same as `advice`, plus the `boil` binary and a short guide to it

So `control` against `advice` shows what the advice is worth, and `advice` against `boil`
what the tool is worth. Every subject gets these, next to its workspace:

- `feature_check.py`, the feature check: hundreds of cases, compared with what the original does.
  If it passes, the features count as working. Subjects don't have to write tests.
- `deletion_check.py`, the deletion check, which also prints the score.
- `time_left.py`.

## Terms

Who does what:
- **Designer**: reads the summary of a round and proposes the next: what to find out, which tasks and
  groups, what to change, and what result would count as success, all before the first run. May
  look for new projects and tasks. A person approves each proposal.
- **Proctor**: carries out a run: sets it up, starts the clock, scores it. Mostly `proctor.py`.
- **Subject**: the LLM being tested, for one run only. It knows only its prompt.
- **Analyst**: studies finished runs, transcripts included, and writes the summary for the designer.

What they work on:
- **Project**: the code being cut down, such as git.
- **Task**: a project and the features to keep, such as git with `git log --oneline`.
- **Group**: what a subject is given: control, advice or boil. `bench.py` calls it ARM.
- **Run**: one subject doing one task, once. **Round**: a set of runs planned together.
- **Feature check**: do the features still work? `feature_check.py` runs it. Each input in it is a **case**.
- **Deletion check**: was this made only by deleting? It enforces the **deletion rule**. `deletion_check.py` runs it.
- **Valid commit**: one that passes both checks.
- **Hidden cases**: more feature cases, which the subject never sees. Only the first round has them.
- **Score**: the lines and files left. `deletion_check.py` prints it too.
- **Result**: the smallest valid commit of a run. In the first round it must pass the hidden cases too.

Avoid "test" alone: it could be a case, a run, or a project's own test suite.

`boil` is the tool, and "the boil group" is the group. Subjects "reduce" a project.

## Running it

```bash
make frozen-boil
python3 bench/bench.py setup jq control /some/dir/jq-control   # prints the prompt
python3 bench/bench.py start /some/dir/jq-control              # starts the clock
# give the prompt to a fresh subject at once. When it's done:
python3 bench/bench.py history jq /some/dir/jq-control /path/to/transcript.jsonl
python3 bench/bench.py calls /path/to/transcript.jsonl   # every command it ran
python3 bench/bench.py audit /path/to/transcript.jsonl
```

Use a directory outside this repo, so the subject doesn't stumble on the cases or a finished
`after/`. Run one subject at a time, as they compete for processors. Read the commands too:
a subject given boil may never run it.

### With the proctor script

`proctor.py` does everything around a run that needs no judgement, so that each run can have its
own machine and the proctor only has to start the subject:

```bash
python3 bench/proctor.py before jq control /some/dir/jq-control --hide-boiler
# it prints the two things to do now: start the clock, and start the subject with a one-line prompt
python3 bench/proctor.py after /some/dir/jq-control /path/to/transcript.jsonl bench-runs/jq-control --push
```

For the boil group, `before` builds the boil that the round was approved with, and stops if its hash isn't
the one in `frozen.json`. `judge.py` then decides from the `run.json` files whether boil helped.

`before` checks that the untouched project passes, times its build so that machines can be compared,
and waits until nothing else uses the processors. `--hide-boiler` then empties this repository's
folder, as it holds the hidden cases' seeds and earlier results. It refuses if anything isn't on
the remote, and prints how to get the folder back. Ignored files, such as a built `boil`, are lost.

`after` stops what the run left running, scores each commit, and collects the code at each commit,
the subject's scripts and report, and the original licenses. `--push` puts them on the current branch,
unless it finds something like an email address or a key. The transcript is never included.

## Scoring

`history` scores every commit made in time. A commit is **good** if

1. it passes the deletion check (`tests/subset_rule.py` has the rule),
2. it passes every case of the feature check, and
3. it passes the hidden cases, if the task has any: others of the same random kinds, made with other
   seeds. New tasks have none, and say `"hidden_cases": false`.

Good commits are compared on lines of code left (no blanks, comments or vendored code),
then files, and on time and cost. Cost is in input-token equivalents: output counts 5
times, cached reads 0.1 and cache writes 1.25.

`audit` reports the peak context and whether the run was compacted, and lists any commands
that mention a path inside this repo (it assumes a checkout named `boiler`).

## Results

- [results-15min.md](results-15min.md): all five tasks, three groups

The ones below are from an earlier version, in which subjects had to write their own checks.
They can't be compared with the one above. Commit 07699d9 has the code for them.

- [results-git.md](results-git.md): the fair test, on a project boil had never seen
- [results-sqlite.md](results-sqlite.md): SQLite in 15 minutes
- [results-sqlite-hour.md](results-sqlite-hour.md): SQLite in an hour
- [results-sqlite-guided.md](results-sqlite-guided.md): the same with more advice and a checker
- [results-bash.md](results-bash.md)

## Tasks

| Task | Keep only | Lines | Cases | Held cases |
|---|---|---|---|---|
| `tree-sitter` | printing query matches | 73,494 | 479 | 300 |
| `bash` | non-interactive scripts | 675,471 | 494 | 250 |
| `jq` | `jq .` | 66,108 | 452 | 350 |
| `git` | `git log --oneline` | 1,214,645 | 107 | 60 |
| `sqlite` | `sqlite3d FILE "SELECT * FROM t"` | 921,112 | 431 | 360 |
| `micropython` | running a script in a small Python | 557,935 | 500 | none |
| `redis` | `SET`, `GET` and `DEL` over a Unix socket | 474,573 | 255 | none |

The first five have been used while changing boil, so they no longer show how it does on a
project it has never seen. The last two are for round 2: agents that hadn't worked on boil wrote them
after it was frozen, and nobody may try boil on them before the runs.

## Adding a task

Add `tasks/NAME.json` with the source directory (or `repository`, `tag` and `commit`, which
are downloaded to `~/.cache/boil-bench` when first needed), vendored globs, and the features
to keep. `prepare` is an optional script that edits the original first. `c_like` and
`hash_like` list extra extensions whose comments the line count should skip.

Run the check over and over on the untouched project before using a task: a case that fails once in
a few hundred times, as with a random hash seed, would reject good commits.

Add `tasks/NAME/cases.py`, as described in `feature_check.py`. The cases decide what "works" means,
so cover each listed feature, with random cases as well as fixed ones. One pass over them should
take a few seconds, as subjects and boil run it hundreds of times.
