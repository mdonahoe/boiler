# SQLite with an hour each

Written before any of these runs.

- Arms: `raw`, and `boil_dev`, where the agent also gets boil's source and is asked to
  improve it. Time and tokens spent on that count.
- Two runs per arm, one at a time: raw 1, boil 1, raw 2, boil 2. 60 minutes, no token limit.
- Every boil run starts from boil at `10a5ade`, not from another run's changes.
- **Every commit is scored**, with the larger hidden set: the 71 fixed databases and 1,000
  random ones. The first 151 are the earlier set. That set missed a bug in the 15-minute
  comparison, which is why this one is larger.
- The result is two charts: lines left against cost, and against time. A commit is
  **good** if it is valid and passes all 1,071. Others are drawn as broken.
- Boil does better if, comparing each arm's good commits, it reaches a given size for
  less, and if its smallest good commit is smaller. If only one holds, that is a mixed
  result. With two runs per arm, neither would be proof.
- All runs are reported.

SQLite is no longer unseen for whoever changes boil in these runs, so a better boil here
isn't evidence that it is better elsewhere. That needs another project.

# Results

![Lines left against cost and time](results-sqlite-hour.svg)

| | raw 1 | raw 2 | boil 1 | boil 2 |
|---|---|---|---|---|
| Final lines | 16,139 | 169,772 | 27,151 | 22,141 |
| Final files | 62 | 284 | 63 | 62 |
| Hidden databases passed (1,071) | 1,070 | 1,004 | 1,071 | 1,070 |
| **Smallest commit that passes everything** | none | 240,861 | 27,151 | 108,497 |
| Good commits | 0 of 12 | 1 of 5 | 15 of 15 | 2 of 11 |
| Cost of the whole run | 9.2M | 5.0M | 5.8M | 5.0M |
| Peak context | 587k | 304k | 304k | 299k |

**By the rule above, the result is mixed.** Boil's smallest good commits are smaller than
raw's (27,151 and 108,497, against 240,861 and none). But raw 2 reached the only size where
both arms have good commits for less: 240,861 lines for 0.7M, where boil 2 needed 1.3M and
boil 1 2.2M to get that low. Below that size, only boil has good commits.

**It also depends on how strict the rule is.** Raw 1 is smaller than both boil
runs, and reached 23,175 lines for 2.9M, where boil 1 had 44,115 for 3.2M and boil 2 had
34,361 for 3.7M. It fails one database of 1,071, in every commit but the first, which fails
two. Boil 2 also ends one database short. If one failure were allowed, the smallest would be:
raw 15,565 and 240,861, boil 27,151 and 22,141.

So: the best run was raw, the worst run was raw, and both boil runs landed close together.

## What happened

- **Raw 1** resolved `#if`s, deleted by coverage, then cut by hand, testing against about
  1,400 databases. It fixed several bugs its earlier checks had missed. It
  still crashes on a column added with no default (`ALTER TABLE t ADD COLUMN b`) if any row
  is older than the column. That is common in real databases. It fails only one hidden test
  because the random tests always give an added column a default.
  On 300 new databases with such columns it [crashes on 163](results-sqlite-guided.md).
- **Raw 2** spent most of the hour rewriting the read path in about 4,400 lines. It
  couldn't be made deletions-only. A coverage pass in the last minutes broke 67 databases.
- **Boil 1** ran boil for about 15 minutes of the 58, and cut by hand and with its own
  scripts for the rest. Every commit was correct.
- **Boil 2** went from 199,782 to 48,116 lines in 8 minutes, mostly with boil. That step
  broke values over about 1 MB, and nothing later noticed.
- **Neither boil agent changed boil**, though both looked at its source. So "agents will
  improve the tool as they use it" got no support here.
- Both boil agents lost 3 to 5 minutes to the same boil bug: when its coverage build
  failed to link, it reported nothing to remove instead of an error.

## Caveats

- Two runs per arm. The spread between raw 1 and raw 2 is far larger than any difference
  between the arms.
- The container restarted early in raw 1. The longest gap in its log is about 2 minutes.
- A 1,071-database test still isn't proof that a version is correct.

## Afterwards

That last bug is fixed. On boil 1's tree from just before it hit the bug, 75 seconds of
`--level blocks` removed nothing with the old boil and 6,369 lines with the new one. If such
a build still fails, boil now says so. None of the results above include the fix.

Not fixed: the first pass on an untouched project, which did badly in all five boil runs
here and in the 15-minute set, because SQLite's build reads every file in the project.
