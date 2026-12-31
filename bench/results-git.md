# Results: git, three runs per arm

Written before the first run:

- Task `git`. Boil has never been run on it. The `boil` binary is built from
  commit 7aa9d82 (sha256 a58a8294c53aae63...) and doesn't change until all runs are done.
- 15 minutes and 50,000 tokens, one agent at a time, arms alternating, raw first.
- A run counts if it is valid and passes all 47 hidden cases. Runs that count are
  compared on lines left, then files, using the last commit within both limits.
- Also reported: the same for 15 minutes with no token limit, and other token limits.
- Every run is reported. Both prompts give the same advice on committing.

Everything below was written after the runs. Lines are code lines, starting from
1,214,645 in 4,683 files. (1,214,977 elsewhere: the scorer used to count the text of
one linked file. That was fixed after the first boil run, and changes no comparison.)

## By the rules above: 15 minutes and 50,000 tokens

| Run | Lines | Files | Hidden | Valid | Counts |
|---|---|---|---|---|---|
| raw 1 | nothing committed | | | | |
| raw 2 | nothing committed | | | | |
| raw 3 | nothing committed | | | | |
| boil 1 | 91,107 | 623 | 47/47 | **no** | no |
| boil 2 | 308,700 | 1,003 | 47/47 | yes | **yes** |
| boil 3 | 123,971 | 1,002 | 45/47 | yes | no |

One boil run reduced git within the limits and passed everything; no raw run did.
In boil 1 the agent deleted too much of `trace2.c` and put two declarations back in
the wrong order, so its result isn't made only by deleting. Boil 3 fails "multi pack
index" and "missing parent".

## 15 minutes, no token limit

| Run | Lines | Files | Hidden | Valid | Counts | Peak tokens |
|---|---|---|---|---|---|---|
| raw 1 | 19,765 | 353 | 45/47 | yes | no | 78,419 |
| raw 2 | 14,936 | 331 | 46/47 | yes | no | 75,569 |
| raw 3 | 24,880 | 286 | 47/47 | yes | **yes** | 72,846 |
| boil 1 | 41,437 | 342 | 47/47 | **no** | no | 53,469 |
| boil 2 | 87,383 | 475 | 47/47 | yes | **yes** | 66,963 |
| boil 3 | 40,144 | 330 | 46/47 | yes | no | 56,664 |

**Without the token limit raw wins**: 24,880 lines against 87,383, and every raw run
is smaller than every boil run. Failures: "missing parent" (raw 1, boil 3) and
"damaged head" (raw 1, raw 2).

## Other token limits

Lines at the last commit within 15 minutes and each limit:

| Run | 30k | 40k | 50k | 60k | 70k | 80k and up |
|---|---|---|---|---|---|---|
| raw 1 | - | - | - | - | 20,303 (doesn't build) | 19,765 |
| raw 2 | - | - | - | - | - | 14,936 |
| raw 3 | - | - | - | - | 62,744 | 24,880 |
| boil 1 | 309,653 | 309,653 | 91,107 | 41,437 | 41,437 | 41,437 |
| boil 2 | 309,657 | 309,657 | 308,700 | 308,700 | 87,383 | 87,383 |
| boil 3 | 309,654 | 140,748 | 123,971 | 40,144 | 40,144 | 40,144 |

At 30k all three boil runs are valid and pass 47/47. The raw runs have nothing until 70k.

## What the agents did

- **Boil's first `--level dead` pass did nearly all of boil's work**: 1.21 million to
  about 310,000 lines in under two minutes, in all three runs.
- **After that boil cost time.** Later passes kept almost no trials (0 of 0, 0 of 18,
  0 of 61, 1 of 43) with thousands of removable functions left. The agents wrote their
  own scripts, using `--gc-sections` and gcov, for the rest.
- **`--cut` failed both times it was tried.** Boil 1 and boil 2 each named about 140
  `cmd_*` functions at once. It ran for 3 and 4.7 minutes, printed nothing, changed
  nothing, and was killed by the agent's own timeout. Boil 3 never tried it.
- The three agents spent roughly 6 to 7 of their 15 minutes in boil commands.
- **Raw agents built their own reducer first** (coverage, reachability, then statement
  by statement) and made their first commit after 50,000 tokens, although told to
  commit after every step.

`audit` lists `/..` as a forbidden path for some runs in both arms. Those are relative
paths inside the run's own directory; no agent opened this repo.

## Caveats

- Three runs per arm, and one counted result per arm under either limit. That is an
  indication, not proof.
- The token limit was applied afterwards. Agents were told about it but can't measure
  their own use, and a raw agent that could might commit sooner.
- "Missing parent" and "damaged head" are broken repositories, which the task
  description doesn't mention. They were in the hidden tests before the first run, so
  they count, but that is partly the task's fault. Without those two, all three raw runs
  would pass everything without a token limit.
- Boil has now been run on git, so git is no longer held out. A changed boil needs
  another project for a fair test.
