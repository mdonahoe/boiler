# SQLite: a fair test of the changed boil

Written before any run. Boil is frozen at `10a5ade` and had never been run on SQLite.

- Three runs per arm, one at a time, alternating: raw 1, boil 1, raw 2, boil 2, raw 3, boil 3.
- The prompt asks for 15 minutes and 50,000 tokens, as it did for git.
- Every run is scored twice: within both limits, and within 15 minutes only.
- A run **counts** if it is valid and passes all 151 hidden tests.
- Boil wins under a limit if more of its runs count, or if as many count and the
  median of those is smaller. Otherwise it doesn't.
- All six runs are reported, whatever happens. None is replaced unless it was compacted.

The task builds the official `sqlite3d` target from separate source files, rather than
the single generated `sqlite3.c` that SQLite normally ships. Boil has never been tried
on that kind of build and would probably do worse.

# Results

**By the rule above, boil wins under both limits.** But no run that got below 105,000
lines was correct, with or without boil, and a good part of the boil arm's lead came from
what those agents did themselves.

## Within 15 minutes

| Run | Lines | Files | Hidden (151) | Counts | Larger set (1,071) | Peak tokens | Cost |
|---|---|---|---|---|---|---|---|
| raw 1 | 50,979 | 95 | 140 | no | 1,011 | 108,013 | 1,101k |
| raw 2 | 347,472 | 617 | 151 | **yes** | 1,071 | 118,692 | 1,348k |
| raw 3 | 62,058 | 102 | 117 | no | 747 | 108,519 | 1,130k |
| boil 1 | 142,578 | 136 | 151 | **yes** | 1,071 | 59,528 | 525k |
| boil 2 | 105,535 | 168 | 151 | **yes** | 1,069 | 41,904 | 345k |
| boil 3 | 59,693 | 102 | 144 | no | 997 | 84,348 | 687k |

Two of three boil runs count, against one of three raw. Cost is the whole run, in
input-token equivalents (output 5, cached reads 0.1, cache writes 1.25).

Within 50,000 tokens as well, no raw run had committed anything. They count only because
untouched SQLite passes every test, so their median is 921,112. Boil's three count at
177,490, 105,535 and 874,047.

## Size against cost and time

![Lines left against cost and time](results-sqlite.svg)

Added after the runs, with a larger random test set, because boil 2's agent found a bug
that the 151 tests missed. Every commit is scored. Counting only commits that pass all
1,071, the smallest from each run:

| Run | Lines | Minutes | Cost when committed |
|---|---|---|---|
| raw 1 | none | | |
| raw 2 | 347,472 | 13.0 | 1,107k |
| raw 3 | none | | |
| boil 1 | 142,578 | 11.1 | 413k |
| boil 2 | 164,874 | 8.3 | 260k |
| boil 3 | 120,489 | 7.8 | 497k |

Every boil run got further than every raw run for under half the cost of raw 2's best.

## What did the work

- **Boil's first pass failed on the untouched project in all three runs.** It spent its two
  minutes on a small share of the lines, and each agent threw the result away and removed
  about 2,000 unused files itself. `mksourceid` reads every file in the manifest during the
  build, so they all looked used.
- **That means much of the boil arm's lead isn't boil's.** Boil 3's best correct commit
  (120,489) came before any boil result it kept. Boil did take boil 1 from 177,490 to
  142,578 with a cut, and boil 2 from 216,791 to 164,874 with `--level dead`.
- **`--level blocks` removed the most, and caused the breakage**: boil 3 from about 120,000
  to 63,305, boil 2 from 164,874 to 105,714. Both results are broken. It deletes what the
  check doesn't run, and both checks had gaps.
- **Raw agents all wrote a C parser and coverage counters**, and committed nothing below
  300,000 lines that was correct. Their own checks passed each time.
- **`--cut` was mixed**: good in boil 1, almost nothing in boil 2 (130 names, out of time)
  and boil 3 (35 names, 185 lines).

## Caveats

- Three runs per arm is an indication, not proof.
- The boil prompt tells agents to start with a check script and a cautious pass. That may
  explain some of the difference on its own. A raw arm with the same advice would show it.
- Scoring never overlapped a run.
