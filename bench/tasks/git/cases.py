"""
Cases for the git task: `git log --oneline` in many kinds of repository, which are made
with the git installed on this machine.
"""

import os
import random
import subprocess

PROGRAM = "git"
BUILD = ["make", "-j4", "git"]
MESSAGES = "any"
COPY = False

ENVIRONMENT = {"PATH": "/usr/bin:/bin", "HOME": "/nonexistent", "LC_ALL": "C", "GIT_CONFIG_NOSYSTEM": "1",
               "GIT_AUTHOR_DATE": "1700000000 +0000", "GIT_COMMITTER_DATE": "1700000000 +0000"}
WORDS = "add fix remove update parser tree index cache test docs build merge read write path".split()


def system_git(directory, *args, data=None):
    """Run the machine's own git."""
    result = subprocess.run(["git", "-c", "init.defaultBranch=main", "-c", "user.name=A", "-c",
                             "user.email=a@example.invalid", *args], cwd=directory, input=data,
                            env=ENVIRONMENT, capture_output=True, check=True)
    return result.stdout.decode().strip()


def history(seed, commits):
    """A fast-import stream with branches, merges, and files that change a little."""
    rng = random.Random(seed)
    out, heads = [], []
    lines = [f"line {i}" for i in range(200)]
    for mark in range(1, commits + 1):
        when = 1600000000 + mark * 3600 + rng.randrange(-20000, 20000)
        message = " ".join(rng.choice(WORDS) for _ in range(rng.randrange(1, 9)))
        if rng.random() < 0.3:
            message += "\n\n" + " ".join(rng.choice(WORDS) for _ in range(20)) + "\n"
        parents = []
        if heads:
            parents = [heads.pop(rng.randrange(len(heads)))]
            while heads and rng.random() < 0.15:
                parents.append(heads.pop(rng.randrange(len(heads))))
            if mark < commits and rng.random() < 0.2:
                heads.append(parents[0])
        if mark == commits:
            parents = (parents + heads)[:8]
        lines[rng.randrange(len(lines))] = f"line {mark} {rng.random()}"
        content = "\n".join(lines)
        out.append(f"commit refs/heads/main\nmark :{mark}\n"
                   f"committer A <a@example.invalid> {when} +0100\ndata {len(message)}\n{message}\n")
        out += [("from" if i == 0 else "merge") + f" :{p}\n" for i, p in enumerate(parents)]
        out.append(f"M 100644 inline src/file{mark % 7}.txt\ndata {len(content)}\n{content}\n\n")
        heads.append(mark)
    return "".join(out).encode()


def make_example(directory, seed=1, commits=300):
    """A packed repository with an example history."""
    system_git(directory, "init", "-q")
    system_git(directory, "-c", "fastimport.unpackLimit=1", "fast-import", "--quiet", "--force",
               data=history(seed, commits))
    system_git(directory, "reset", "-q", "--hard")
    return directory


SUBJECTS = {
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


def fixed():
    """Yield (name, function), where the function fills a directory and returns
    where to run git."""
    for name, message in SUBJECTS.items():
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


def random_commits(rng, count):
    """Commits with odd messages, dates, encodings and parents."""
    stream = b""
    for mark in range(1, count + 1):
        message = b" ".join(rng.choice(WORDS).encode() for _ in range(rng.randrange(0, 12)))
        for _ in range(rng.choice([0, 0, 1, 3])):
            at = rng.randrange(len(message) + 1)
            message = message[:at] + rng.choice([b"\n", b"\n\n", b"  ", b"\t", b"\xc3\xa9", b"\xff", b"\x01", b"\r\n", b"%h", "\u65e5".encode()]) + message[at:]
        extra = rng.choice([b""] * 6 + [b"encoding ISO-8859-1\n", b"encoding UTF-8\n", b"encoding EUC-JP\n", b"encoding nonsense\n"])
        when = f"{1600000000 + mark * 1000 + rng.randrange(-9000, 9000)} {rng.choice(['+0000', '-0730', '+1245'])}"
        parents = [mark - 1] if mark > 1 else []
        while len(parents) < min(4, mark - 1) and rng.random() < 0.2:
            other = rng.randrange(1, mark)
            if other not in parents:
                parents.append(other)
        stream += commit(message, when=when, extra=extra, mark=mark, parents=parents)
    return stream


def random_repository(seed):
    def fill(d):
        rng = random.Random(seed)
        count = rng.choice([1, 3, 20, 100, 300])
        load(d, random_commits(rng, count) if rng.randrange(2) else history(seed, count), packed=rng.randrange(2))
        for step in rng.sample(["repack", "gc", "detach", "pack-refs", "branch", "later", "tag"], rng.randrange(4)):
            if step == "repack":
                system_git(d, "repack", "-dfq" if rng.randrange(2) else "-adfq", f"--depth={rng.choice([1, 10, 200])}")
            elif step == "gc":
                system_git(d, "gc", "-q")
            elif step == "detach":
                system_git(d, "update-ref", "--no-deref", "-d", "refs/heads/none")
                system_git(d, "checkout", "-q", "-f", "--detach", "HEAD~1" if count > 1 else "HEAD")
            elif step == "pack-refs":
                system_git(d, "pack-refs", "--all")
            elif step == "branch":
                system_git(d, "symbolic-ref", "HEAD", "refs/heads/a/b-" + str(seed))
                system_git(d, "update-ref", "HEAD", "refs/heads/main")
            elif step == "later":
                for i in range(rng.randrange(1, 4)):
                    system_git(d, "commit", "-q", "--allow-empty", "-m", f"later {i}")
            else:
                system_git(d, "tag", "-a", "-m", "a tag", "v1")
        return d
    return fill


def cases(kind):
    if kind == "check":
        yield from fixed()
    first = {"check": 100, "held": 49380077}[kind]
    for seed in range(first, first + 60):
        yield f"random {seed}", random_repository(seed)


def write(path, fill):
    repository = os.path.join(path, "repository")
    os.makedirs(repository)
    with open(os.path.join(path, "where"), "w") as f:
        f.write(os.path.relpath(fill(repository), path))


def command(program, path):
    with open(os.path.join(path, "where")) as f:
        return [program, "log", "--oneline"], os.path.join(path, f.read())
