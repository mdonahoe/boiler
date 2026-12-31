#!/usr/bin/env python3
"""
Hidden tests for the git task: compares `git log --oneline` from the original
and submitted programs in many kinds of repository.

Usage: hidden.py ORIGINAL_DIR SUBMISSION_DIR
"""

import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_log import build, history, log, make_example, system_git

MESSAGES = {
    "empty": b"",
    "only newlines": b"\n\n\n",
    "leading blank lines": b"\n\n  first words\nsecond line\n\nbody\n",
    "wrapped subject": b"one\ntwo\nthree\n\nbody\n",
    "trailing spaces": b"subject   \t \n\nbody",
    "long": b"word " * 3000,
    "utf-8": "caf\u00e9 \u65e5\u672c\u8a9e \U0001f600\n".encode(),
    "invalid utf-8": b"bad \xff\xfe bytes\n",
    "control characters": b"bell \x07 tab \t escape \x1b[31m red\n",
    "carriage returns": b"dos subject\r\n\r\nbody\r\n",
    "percent signs": b"100% %h %s %%\n",
}


def commit(message, when="1600000000 +0000", extra=b"", mark=1, parents=()):
    links = b"".join((b"from" if i == 0 else b"merge") + b" :%d\n" % p for i, p in enumerate(parents))
    return (b"commit refs/heads/main\nmark :%d\ncommitter A <a@example.invalid> %s\n%sdata %d\n%s\n%s\n"
            % (mark, when.encode(), extra, len(message), message, links))


def load(directory, stream, packed=False):
    system_git(directory, "init", "-q")
    limit = "1" if packed else "1000000"
    system_git(directory, "-c", "fastimport.unpackLimit=" + limit, "fast-import", "--quiet", "--force",
               "--date-format=raw-permissive", data=stream)
    return directory


def cases():
    """Yield (name, function), where the function fills a directory and returns
    where to run git."""
    for name, message in MESSAGES.items():
        yield "message: " + name, lambda d, m=message: load(d, commit(m) + commit(b"next\n", mark=2, parents=[1]))
    latin = b"encoding ISO-8859-1\n"
    yield "message: latin-1", lambda d: load(d, commit(b"caf\xe9 cr\xe8me\n", extra=latin))
    yield "message: unknown encoding", lambda d: load(d, commit(b"caf\xe9\n", extra=b"encoding nonsense\n"))

    for seed, commits in [(2, 1), (3, 2), (4, 30), (5, 120), (6, 400), (7, 1500)]:
        yield f"loose, {commits} commits", lambda d, s=seed, c=commits: load(d, history(s, c))
        yield f"packed, {commits} commits", lambda d, s=seed, c=commits: make_example(d, s, c)

    def repacked(d):
        make_example(d, 8, 500)
        system_git(d, "repack", "-adfq", "--depth=50", "--window=50")
        return d

    def several_packs(d):
        make_example(d, 9, 200)
        for i in range(3):
            system_git(d, "commit", "-q", "--allow-empty", "-m", f"later {i}")
            system_git(d, "repack", "-dq")
        system_git(d, "commit", "-q", "--allow-empty", "-m", "loose")
        return d

    def after_gc(d):
        make_example(d, 10, 300)
        system_git(d, "gc", "-q")
        return d

    def multi_pack_index(d):
        several_packs(d)
        system_git(d, "multi-pack-index", "write")
        return d

    def detached(d):
        make_example(d, 11, 100)
        system_git(d, "checkout", "-q", "--detach", "HEAD~20")
        return d

    def packed_refs(d):
        make_example(d, 12, 50)
        for i in range(20):
            system_git(d, "branch", f"topic/{i}")
        system_git(d, "tag", "-a", "-m", "a tag", "v1")
        system_git(d, "pack-refs", "--all")
        return d

    def other_branch(d):
        make_example(d, 13, 60)
        system_git(d, "checkout", "-q", "-b", "feature/deep/name", "HEAD~10")
        system_git(d, "commit", "-q", "--allow-empty", "-m", "on a branch")
        return d

    def subdirectory(d):
        return os.path.join(make_example(d, 14, 40), "src")

    def inside_git_directory(d):
        return os.path.join(make_example(d, 15, 40), ".git")

    def worktree(d):
        make_example(d, 16, 80)
        system_git(d, "worktree", "add", "-q", "-b", "side", "linked", "HEAD~5")
        return os.path.join(d, "linked")

    def bare(d):
        make_example(d, 17, 80)
        system_git(d, "clone", "-q", "--bare", ".", "bare.git")
        return os.path.join(d, "bare.git")

    def alternates(d):
        make_example(d, 18, 80)
        system_git(d, "clone", "-q", "--shared", ".", "copy")
        return os.path.join(d, "copy")

    def octopus(d):
        stream = commit(b"root\n")
        for i in range(2, 9):
            stream += commit(b"side %d\n" % i, when=f"{1600000000 + i} +0000", mark=i, parents=[1])
        return load(d, stream + commit(b"octopus\n", when="1600000100 +0000", mark=9, parents=range(2, 9)))

    def same_dates(d):
        stream = commit(b"root\n")
        for i in range(2, 30):
            stream += commit(b"c%d\n" % i, mark=i, parents=[i - 1] if i < 6 else [i - 1, i - 5])
        return load(d, stream)

    def clock_skew(d):
        stream = commit(b"root\n", when="1700000000 +0000")
        for i in range(2, 40):
            stream += commit(b"c%d\n" % i, when=f"{1700000000 - i * 5000 * (-1) ** i} -0730", mark=i,
                             parents=[i - 1] if i < 4 else [i - 1, i - 3])
        return load(d, stream)

    def odd_dates(d):
        stream = commit(b"epoch\n", when="0 +0000") + commit(b"far\n", when="99999999999 +0000", mark=2, parents=[1])
        return load(d, stream + commit(b"odd zone\n", when="1600000000 +9999", mark=3, parents=[2]))

    def two_roots(d):
        return load(d, commit(b"a\n") + b"reset refs/heads/main\n" + commit(b"b\n", when="1600000005 +0000", mark=2)
                    + commit(b"join\n", when="1600000009 +0000", mark=3, parents=[1, 2]))

    def signed(d):
        load(d, commit(b"plain\n"))
        tree, parent = system_git(d, "rev-parse", "HEAD^{tree}"), system_git(d, "rev-parse", "HEAD")
        raw = (f"tree {tree}\nparent {parent}\nauthor A <a@b> 1600000001 +0000\ncommitter A <a@b> 1600000001 +0000\n"
               "gpgsig -----BEGIN PGP SIGNATURE-----\n \n abc\n -----END PGP SIGNATURE-----\nstrange header\n\nsigned\n")
        name = system_git(d, "hash-object", "-t", "commit", "-w", "--stdin", "--literally", data=raw.encode())
        system_git(d, "update-ref", "HEAD", name)
        return d

    def no_commits(d):
        system_git(d, "init", "-q")
        return d

    def missing_parent(d):
        load(d, commit(b"one\n") + commit(b"two\n", when="1600000001 +0000", mark=2, parents=[1]))
        name = system_git(d, "rev-parse", "HEAD~1")
        os.remove(os.path.join(d, ".git", "objects", name[:2], name[2:]))
        return d

    def damaged_head(d):
        make_example(d, 19, 5)
        with open(os.path.join(d, ".git", "HEAD"), "w") as f:
            f.write("nonsense\n")
        return d

    for function in (repacked, several_packs, after_gc, multi_pack_index, detached, packed_refs, other_branch,
                     subdirectory, inside_git_directory, worktree, bare, alternates, octopus, same_dates,
                     clock_skew, odd_dates, two_roots, signed, no_commits, missing_parent, damaged_head):
        yield function.__name__.replace("_", " "), function
    yield "outside a repository", lambda d: d


def main():
    everything = list(cases())
    programs = []
    for directory in sys.argv[1:3]:
        errors = build(os.path.abspath(directory))
        if errors:
            print(json.dumps({"passed": 0, "total": len(everything), "failures": ["build failed: " + errors[-500:]]}))
            return
        programs.append(os.path.join(os.path.abspath(directory), "git"))
    failures = []
    for name, fill in everything:
        with tempfile.TemporaryDirectory() as directory:
            where = fill(directory)
            if log(programs[0], where) != log(programs[1], where):
                failures.append(name)
    print(json.dumps({"passed": len(everything) - len(failures), "total": len(everything), "failures": failures}))


if __name__ == "__main__":
    main()
