# Results: 15 minutes, five projects, three arms

Written before the first run:

- One run of each arm on each project: 15 runs, one at a time, in the order control, advice,
  boil for the first project, then starting one arm later for each next project.
- Every agent has the same functional check, edit check and clock. `advice` adds what worked
  in earlier runs; `boil` adds that and the tool.
- A run's result is its smallest good commit in 15 minutes: one that follows the rules and
  passes every case it was given and every held one. Also reported: its last commit, cost,
  and when it first got under some sizes.
- The tool helps if `boil` has fewer lines than `advice` on at least four of the five. The
  advice helps if `advice` has fewer than `control` on at least four.
- Every run is reported. boil doesn't change until all runs are done.

To keep in mind:

- One run per cell, so a small difference means nothing.
- boil has been used on all five projects while it was being built. While setting this up, a
  trial on jq and git showed it stalling, and two stalls were fixed before the first run: one
  needed function held up the removal of all others, and small off switches took most of the
  time on a large project.
- The advice was written from runs on some of these projects.

Changed after the second run: `cases.py`, which agents can read, gave the seed for the held
cases. The advice agent on tree-sitter noticed and reported it, and says it didn't use it. The held
seeds were replaced before anything was scored, and agents' copies no longer have them.

Changed after run 10 (git, control), before scoring anything: that run is void and will be
done again after the others. A subagent analysing the finished bash runs left 19 stuck copies
of reduced bash running, which took up much of the processor for most of it. They were stopped
15 seconds into run 11. The new run replaces the old one whichever is better. The tree-sitter and
jq analyses overlapped with run 9 (bash, advice) but left nothing running. No more analyses will
run during a timed run.

Fixed after run 12, before scoring anything: scoring made its cases in a temporary folder and then
renamed it, but two git cases (a linked worktree and a shared object store) hold absolute paths.
They then failed for every version, the original included. Agents' own copies of the cases were
always made in place, so no run was affected.

The second git control run is void too: the account's usage limit stopped it part way. A third
run replaces it, again whichever is better. Neither void run is scored.
