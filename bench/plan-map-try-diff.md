# Plan: map, try and diff

To start once the 15 runs in `results-15min.md` are finished. Until then boil doesn't change.

The idea: boil gathers facts and runs trials, and the LLM makes the judgements. boil guesses
as little as possible. In 12 runs without boil, about 43% of the tokens that weren't fixed
overhead went on writing and fixing deletion scripts, and 21% on reading.

- **`boil map`**: a table per folder or file: size, whether it is compiled, linked, run or
  opened, by which build step, and what mentions it. Facts from the compiler and linker come
  first; counts of where file names show up cover the rest.
- **`boil try LIST`**: takes a scored list of files, folders, functions and macros. Tries them
  in that order, splits batches that fail, and stores what went, what failed and the first
  useful error. A known failure isn't tried again unless the code has changed.
- **`boil diff`**: compares a trial's output with the original's, for an LLM to read.
  - Build output: ignore digits, white space, hex, temporary and trial paths, and whatever
    differs between two runs of the original. Don't depend on order, as `make -j` mixes it.
    Match compiler messages by file and text, and say how many lines differ only in numbers.
  - Output of the check: exact, as a different number is a bug.
  - Print only real differences, errors first, with a limit. Sum up lost compile lines.
  - Pair changed lines in order, limit the comparisons, and don't let one line pair with
    another far ahead, as that stops all those between from matching.

Trials that pass are committed to the `boiling` branch through boil's own index, and failed ones
are recorded with their error, so a deletion can be undone on its own.

## The check decides

From the next round, agents treat the check as the whole specification. They don't write tests or
fuzzers, and don't keep code for its intent: if the check passes, the code wasn't needed. The
current prompt says not to write tests, but also that new cases will be scored, and most agents
took that as a reason to test further. So the next prompt drops that sentence.

The checks have to earn that trust, and that is work for whoever writes them, once per project,
not for each agent. Known gaps to fill first: supertype queries and a trailing `.` (tree-sitter),
objects with 9 or more keys, newline escapes, parse errors and huge exponents (jq). The feature
list should say either way for anything the check leaves out, such as `$RANDOM` in bash.

## More to keep, from the same projects

Each needs only a `cases.py` and a feature list. Don't run boil on the new ones until the new
commands are finished, so that they can show how it does on something it wasn't tuned on.

| Project | Now | Add | What it should leave instead |
|---|---|---|---|
| git | `log --oneline` | `show HEAD` | trees, blobs and the diff code |
| tree-sitter | query matches | print the whole tree, and `--json` | the parser without the query engine |
| jq | `.` | a few filters, such as `map(select(.x > 1) \| .name)` | the filter compiler and interpreter |
| sqlite | `SELECT * FROM t` | an `INSERT`, then reading the file back | writing, balancing pages, the journal |
| bash | running scripts | `bash -n FILE` | the parser, without running anything |
