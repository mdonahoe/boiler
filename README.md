# Benchmark run backups

Results of 15-minute runs in which coding agents cut open-source projects down to a few features
by deleting code. This branch is a backup, and isn't meant to be merged. The benchmark is in
`bench/` on the other branches.

Each folder is one run, named after the project and what the agent had:
- `control`: the task and its checks
- `advice`: also advice from earlier runs
- `boil`: the advice and the `boil` tool

In each:
- `reduced.tar.gz`: the project as the agent last committed it
- `run.json`: lines and files at each commit, minutes since the start, and tokens used
- `agent-scripts/`: the helper scripts the agent wrote, in their last version. Most expect paths on the
  machine they ran on. Short ones run straight from the command line weren't kept.
- `original-licenses/`: license files that the reduced copy no longer has

These are modified copies: nearly all the code was removed, and features, error handling and
memory clean-up are missing. Don't use them in place of the originals. `source` and `version` in
`run.json` say where each came from. tree-sitter's and bash's are the copies kept in this repository. Each
project stays under its own license.

Nothing here has been scored on the hidden cases yet. `git-control` is void and will be run again:
other programs slowed the machine down while it ran.
