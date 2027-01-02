# Results: bash, three runs per arm

Task `bash`, 15 minutes and 50,000 tokens, one agent at a time, arms alternating.
The metric, limits and number of runs were fixed before the first run. The `boil`
binary was built from commit 061d13a and was the same for all runs. The original
has 675,471 lines in 1,606 files.

Lines and files left, and hidden tests passed out of 92:

| Run | Within 15 min and 50k tokens | Within 15 min only | Peak tokens |
|---|---|---|---|
| raw 1 | 675,471 / 1,606 / 92 (no commit) | 36,946 / 190 / **89** | 115,708 |
| raw 2 | 675,471 / 1,606 / 92 (no commit) | 48,730 / 242 / 92 | 107,156 |
| raw 3 | 675,471 / 1,606 / 92 (no commit) | 50,967 / 192 / 92 | 74,700 |
| boil 1 | 291,323 / 708 / 92 | 66,741 / 245 / **91** | 86,440 |
| boil 2 | 72,417 / 283 / 92 | 69,526 / 252 / 92 | 57,177 |
| boil 3 | 95,430 / 315 / 92 | 95,430 / 315 / 92 | 48,249 |

All runs followed the deletions-only rule and none was compacted.

The token limit was fixed in advance, but where it falls matters. Lines left at
15 minutes for other token limits, counted without rerunning the tests:

| Run | 40k | 50k | 60k | 70k | 80k | 90k | 100k | 110k | 120k |
|---|---|---|---|---|---|---|---|---|---|
| raw 1 | 675,471 | 675,471 | 675,471 | 675,471 | 675,471 | 675,471 | 675,471 | 47,837 | 36,946 |
| raw 2 | 675,471 | 675,471 | 675,471 | 675,471 | 675,471 | 675,471 | 67,707 | 48,730 | 48,730 |
| raw 3 | 675,471 | 675,471 | 675,443 | 675,443 | 50,967 | 50,967 | 50,967 | 50,967 | 50,967 |
| boil 1 | 291,323 | 291,323 | 291,323 | 291,323 | 84,707 | 66,741 | 66,741 | 66,741 | 66,741 |
| boil 2 | 166,512 | 72,417 | 69,526 | 69,526 | 69,526 | 69,526 | 69,526 | 69,526 | 69,526 |
| boil 3 | 642,543 | 95,430 | 95,430 | 95,430 | 95,430 | 95,430 | 95,430 | 95,430 | 95,430 |

## Caveats

- Three runs per arm is a small sample, on one project.
- The raw arm scored nothing at 50k because it had not committed, not because it
  had made no progress. Both prompts say to commit early, but the boil guide also
  says to commit after each step. Some of the difference may come from the guide.
- Boil itself did little in boil 3: one useful run, down to 642,543 lines. The
  agent's own scripts did the rest.
- Agents can't see their token use, and five of the six went over the limit.
- A runaway process used one of the four cores during all six runs. Other short
  commands also ran during raw 2.
- Boil finished no level on this project. One run given 120s took about 160s.
