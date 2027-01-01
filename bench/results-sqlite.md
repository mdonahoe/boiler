# SQLite: a fair test of the changed boil

Written before any run. Boil is frozen at `10a5ade` and had never been run on SQLite.

- Three runs per arm, one at a time, alternating: raw 1, boil 1, raw 2, boil 2, raw 3, boil 3.
- The prompt asks for 15 minutes and 50,000 tokens, as it did for git.
- Every run is scored twice: within both limits, and within 15 minutes only.
- A run **counts** if it is valid and passes all 151 hidden tests.
- Boil wins under a limit if more of its runs count, or if as many count and the
  median of those is smaller. Otherwise it doesn't.
- All six runs are reported, whatever happens. None is replaced unless it was compacted.

The task builds the official `sqlite3d` target from separate source files, rather than
the single generated `sqlite3.c` that SQLite normally ships. Boil has never been tried
on that kind of build and would probably do worse.
