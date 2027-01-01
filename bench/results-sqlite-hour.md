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
