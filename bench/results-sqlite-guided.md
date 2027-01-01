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
