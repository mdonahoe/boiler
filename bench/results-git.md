# Results: git, three runs per arm

Written before the first run:

- Task `git`. Boil has never been run on it. The `boil` binary is built from
  commit 7aa9d82 (sha256 a58a8294c53aae63...) and doesn't change until all runs are done.
- 15 minutes and 50,000 tokens, one agent at a time, arms alternating, raw first.
- A run counts if it is valid and passes all 47 hidden cases. Runs that count are
  compared on lines left, then files, using the last commit within both limits.
- Also reported: the same for 15 minutes with no token limit, and other token limits.
- Every run is reported. Both prompts give the same advice on committing.
