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

## Results

Smallest commit in 15 minutes, in lines. "By the rule" is the one set before the first run: it must pass
the deletion check, the feature check and the hidden cases. "Two checks" leaves the hidden cases out,
which is the rule from the next round on.

| Project | Control, by the rule | Advice | Boil | Control, two checks | Advice | Boil |
|---|---|---|---|---|---|---|
| tree-sitter | 7,225 | 7,407 | 7,504 | 7,225 | 7,407 | 7,200 |
| jq | 4,501 | 1,521 | 2,374 | 4,501 | 1,521 | 2,374 |
| bash | 32,878 | none | 123,349 | 32,878 | 28,293 | 45,526 |
| git | 7,855 | 20,138 | 16,926 | 7,855 | 20,138 | 16,926 |
| sqlite | 116,717 | 44,002 | 75,295 | 38,235 | 44,002 | 58,378 |

- **The tool doesn't pass.** boil had to beat advice on at least 4 of 5. It did on 2 (bash and git), and
  on bash only because advice had no result. By the two checks it is 2 as well (tree-sitter and git).
- **The advice doesn't pass.** It had to beat control on at least 4 of 5. It did on 2 either way.

Cost, in millions of input-token equivalents. The runs all had the same time, so this is what was used in
it, not the cost of reaching the same size:

| | tree-sitter | jq | bash | git | sqlite | Total |
|---|---|---|---|---|---|---|
| Control | 0.83 | 1.46 | 0.90 | 1.53 | 1.26 | 5.98 |
| Advice | 0.68 | 1.87 | 1.30 | 1.15 | 1.11 | 6.11 |
| Boil | 0.68 | 1.16 | 0.62 | 0.33 | 0.62 | 3.41 |

Smallest commit so far that passes both checks, by minute:

| | 5 | 8 | 11 | 15 |
|---|---|---|---|---|
| tree-sitter: control / advice / boil | 11,894 / 14,300 / 8,063 | 11,894 / 11,024 / 8,052 | 7,504 / 11,024 / 7,200 | 7,225 / 7,407 / 7,200 |
| jq | 66,108 / 66,108 / 21,516 | 28,415 / 66,108 / 21,516 | 28,415 / 66,108 / 6,179 | 4,501 / 1,521 / 2,374 |
| bash | 220,586 / 675,471 / 82,728 | 220,586 / 675,471 / 63,376 | 220,586 / 675,471 / 59,387 | 32,878 / 28,293 / 45,526 |
| git | 1,214,645 / 1,214,645 / 275,526 | 1,214,645 / 1,214,645 / 80,833 | 1,214,645 / 1,214,645 / 22,104 | 7,855 / 20,138 / 16,926 |
| sqlite | 921,112 / 921,112 / 149,695 | 921,112 / 236,891 / 75,295 | 116,717 / 126,329 / 60,064 | 38,235 / 44,002 / 58,378 |

boil had the smallest committed version on all five projects at minutes 5, 8 and 11, and lost the lead on three or four
of them in the last four minutes. Part of that is when subjects commit: those without boil often
had nothing that built until late, and their uncommitted work isn't counted.

## How far to trust this

- **One run each, and runs vary a lot.** Three control runs on git ended at 7,855 (the one that counts),
  19,416 (a trial on another machine) and 22,928 (void, on an overloaded machine).
- boil was tuned on all five projects, and two stalls were fixed while setting up.
- The prompt told subjects not to write feature cases, but also that new cases would be scored. Most wrote
  their own, and how much time that took varied.
- The feature checks have gaps, found by analysts and subjects: supertype queries and a trailing `.`
  (tree-sitter), objects with 9 or more keys (jq), starting without `LC_ALL` (bash), `~` in a
  schema (sqlite).
- Subjects in runs 1 and 2 could see the seed of the hidden cases, which was then changed.
- Light jobs ran during runs 9, 11 and 13. Two subjects worked around a safety block on deleting files, or
  went another way after it; nothing outside their own folders was touched.
- Scoring ran while some reduced versions of bash were stuck in loops. The four last commits that failed hidden
  cases were scored again on a quieter machine, with the same failures.
