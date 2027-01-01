# SQLite with an hour, good advice and a validity checker

Written before the run.

- New arm, `guided`: boil with the new `switches` level, a longer guide drawn from what
  worked and failed in [the hour-long runs](results-sqlite-hour.md), and `valid.py`, which
  tells the agent in seconds whether its work follows the rules and what it scores.
- One run, 60 minutes, no token limit, as before. Same machine, prompt and task otherwise.
- Every commit is scored on the same 1,071 databases, so it can go on the same charts.
- Those rarely include a column added with no default, which hid how broken raw 1 was. So
  the last commits of this run and of the four earlier ones are also scored on 300 new
  databases that do (`hidden.py --added 300`).
- It does well if its smallest good commit is under 22,141 lines (boil 2's end, which fails
  one database) and very well if it is under raw 1's 16,139.

**What this can't show.** Boil, the advice and the checker all change at once, so a better
result won't say which one helped. The advice was written by someone who had seen every
earlier run on this same task, and who knew which hidden tests had failed: "include the
plainest form of each feature" and "the largest sizes" are general, but not innocent. And it
is one run, when the earlier ones varied a lot. It shows what the best current setup can do,
not that boil beats raw.

# Results

![Lines left against cost and time](results-sqlite-guided.svg)

**It did not do well.** It ended at 24,508 lines and 66 files, larger than raw 1 and boil 2,
and its smallest good commit is 111,390 lines. Nothing it did after 19 minutes passes every
database. It cost 5.7M and was compacted.

The new databases, run on the last commit of each hour-long run, changed the picture more
than the new agent did:

| | raw 1 | raw 2 | boil 1 | boil 2 | guided |
|---|---|---|---|---|---|
| Final lines | 16,139 | 169,772 | 27,151 | 22,141 | 24,508 |
| Of the first 1,071 databases | 1,070 | 1,004 | **1,071** | 1,070 | 1,053 |
| Of 300 with added columns | **137** | 278 | **300** | 300 | 300 |

- **Raw 1 is much more broken than it looked.** It crashes on 163 of the 300. The first set
  hid that, as its random tables never have an added column without a default. So the
  smallest result so far is not usable for a listed feature.
- **Boil 1 is the only hour-long run that passes everything**, at 27,151 lines.

## What went wrong in the guided run

- 17 of its 18 failures are one bug: for a `WITHOUT ROWID` table with an index that covers
  every column, the right rows come out in another order. The agent found this itself with
  a minute left. It thought this began when it removed the query planner by hand, at 43
  minutes, but the same 17 databases already fail at 33 minutes, after boil's `blocks` step.
- The other is a text value of 2,000,000 characters, cut to 59. Boil's `blocks` step
  deleted that code in this run and in boil 2, as neither check had so large a value. The
  guide said to include the largest sizes. That was not enough.
- It spent the first 16 minutes deleting files and rewriting the shell by hand, before
  running boil. So it did not get the quick start that boil is best at.
- It never ran the `switches` level by itself, but `blocks` includes it.
- `valid.py` was used all through and every commit follows the rules, at no lost time.

## What this suggests

More advice and quicker deletion did not help, as neither was the limit. **Every wrong
result in the five runs came from a check that didn't cover some case**, and each agent
believed its check was good. Boil deletes what the check never runs without saying what that
was. Listing the conditions it is about to delete, such as "values over 1,000,000 bytes" or
"an index that covers every column", would let the agent spot the ones that matter.
