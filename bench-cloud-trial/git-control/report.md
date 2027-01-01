The project is down to 19,416 lines in 221 files, from 438,682 lines in 1,885 files after the first step (tests, translations and scripts removed). The last commit, fd2ae6e, passes `valid.py` and 107 of 107 cases with `check.py --clean`.

- **Removed:** all other commands, config reading, the index, diffs, multi-pack-index and commit-graph reading, hashing and docs. The Makefile is now a short object list.
- **How:** I hand-cut the path from `main` through finding the repository, HEAD, the commit walk, object reading, abbreviation and printing. Scripts then deleted what the linker, a name search and `gcc -MM` showed was unused.
- **Odd naming:** the log loop now lives in `cmd_cherry` in `builtin/log.c`, because its original lines were closest to a plain log. Arguments are ignored, so every `git` command behaves like `git log --oneline`.
- **Possible gaps:** repository format and pack or index corruption checks are mostly gone. Delta bases are no longer cached, so very large repositories will be slower.
- **Not finished:** a last step to drop unlinked objects emptied the tree by mistake. I reset it and re-ran both checks.
- **Next:** resolve the `#if` blocks in `git-compat-util.h` and `compat/posix.h`, which are still whole. Then prune the headers restored whole, drop leftover trace2, bloom and config code, and try line-by-line deletion, which I never started.
- **In the way:** the rule that lines keep their original order cost several rounds of rewriting, and my name search kept too much, so some files had to be restored whole.
