{boil_guide}

### Improving boil
The source of `boil` is at {tools}/boiler, in its own git repository. You are
encouraged to change it: if boil is slow, stalls, misses something or breaks things,
fixing or extending it is often a better use of your time than a one-off script, and
your changes will be kept for others. Its guide is `AGENTS.md`, and deleting code is in
`src/boil/minimize/`. Changes must work for any project, so don't mention this one by
name. Build and install it with:
```
cd {tools}/boiler && make boil && cp boil {tools}/boil
```
Run `go test ./minimize` in `src/boil` before you commit there. You don't need the issue
tracker, `make test`, or the other session steps in `AGENTS.md`. Commit your changes to
boil in that repository, with a message that says what problem you hit. They don't
affect your score except through what boil then does for you, and the time counts.
