#!/usr/bin/env python3
"""
Builds ./git, then checks that `git log --oneline` prints what is recorded in
test_log.txt for an example repository. The repository is made with the git
installed on this machine, not with the one being tested.
"""

import os
import random
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
WORDS = "add fix remove update parser tree index cache test docs build merge read write path".split()


def environment(home):
    return {"PATH": "/usr/bin:/bin", "HOME": home, "LC_ALL": "C", "GIT_CONFIG_NOSYSTEM": "1"}


def system_git(directory, *args, data=None):
    """Run the machine's own git."""
    result = subprocess.run(["git", "-c", "init.defaultBranch=main", "-c", "user.name=A", "-c",
                             "user.email=a@example.invalid", *args], cwd=directory, input=data,
                            env=environment(directory), capture_output=True, check=True)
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


def log(git, directory):
    """Return [exit status, stdout, whether there was any stderr]."""
    try:
        result = subprocess.run([git, "log", "--oneline"], cwd=directory, env=environment("/nonexistent"),
                                capture_output=True, timeout=20, stdin=subprocess.DEVNULL)
    except (subprocess.TimeoutExpired, OSError) as error:
        return [type(error).__name__, b"", False]
    return [result.returncode, result.stdout, bool(result.stderr)]


def build(directory):
    """Build git in a directory. Returns what went wrong, if anything."""
    result = subprocess.run(["make", "-j4", "git"], cwd=directory, capture_output=True, text=True)
    return result.stderr[-3000:] if result.returncode else ""


class TestLog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        errors = build(HERE)
        if errors:
            sys.stderr.write(errors)
            raise RuntimeError("failed to build git")

    def test_log_oneline(self):
        with open(os.path.join(HERE, "test_log.txt"), "rb") as f:
            expected = f.read()
        with tempfile.TemporaryDirectory() as directory:
            make_example(directory)
            self.assertEqual([0, expected, False], log(os.path.join(HERE, "git"), directory))


if __name__ == "__main__":
    unittest.main()
