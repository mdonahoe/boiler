#!/usr/bin/env python3
"""
Check that a reduced project still follows the benchmark's rules, and show its size.

    valid.py          check the rules and the size of the working tree (seconds)
    valid.py --test   also build and test a clean copy of it, as scoring does

It looks at the files that git tracks, as they are now, committed or not, and uses the
same code as the scoring. It can't tell whether a listed feature still works.

setup copies this next to the agent's other tools, with its settings in valid.json.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]

try:
    from subset_rule import check_tree
except ImportError:  # in the boiler repository
    from tests.subset_rule import check_tree
from size import measure


def git(workspace, *args):
    return subprocess.run(["git", "-C", workspace, *args], check=True, capture_output=True).stdout


def original(workspace, tools):
    """The project as it was in the first commit, kept for next time."""
    path = os.path.join(tools, ".original")
    if not os.path.isdir(path):
        root = git(workspace, "rev-list", "--max-parents=0", "HEAD").decode().split()[-1]
        fresh = tempfile.mkdtemp(prefix=".original_", dir=tools)
        archive = subprocess.Popen(["git", "-C", workspace, "archive", root], stdout=subprocess.PIPE)
        subprocess.run(["tar", "x", "-C", fresh], stdin=archive.stdout, check=True)
        if archive.wait() != 0:
            raise RuntimeError("could not export the first commit")
        os.rename(fresh, path)
    return path


def export(workspace, directory):
    """Copy the tracked files as they are now."""
    for name in git(workspace, "ls-files", "-z").decode("utf-8", "surrogateescape").split("\0"):
        source, target = os.path.join(workspace, name), os.path.join(directory, name)
        if name and os.path.lexists(source):
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copy2(source, target, follow_symlinks=False)


def find_problems(before, after, protected):
    problems = check_tree(before, after)
    for name in protected:
        try:
            with open(os.path.join(before, name), "rb") as f, open(os.path.join(after, name), "rb") as g:
                if f.read() != g.read():
                    problems.append(f"{name}: protected file was changed")
        except FileNotFoundError:
            problems.append(f"{name}: protected file was deleted")
    return problems


def main(args):
    with open(os.path.join(HERE, "valid.json")) as f:
        task = json.load(f)
    workspace = task["workspace"]
    before = original(workspace, HERE)
    with tempfile.TemporaryDirectory(prefix="valid_") as after:
        export(workspace, after)
        problems = find_problems(before, after, task["protected"])
        size = measure(after, task)
        if "--test" in args:
            test = subprocess.run(["timeout", "-k", "5", "600", "sh", "-c", task["test_command"]],
                                  cwd=after, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
            if test.returncode != 0:
                problems.append("the tests fail in a clean copy:\n" + test.stdout[-1500:])
    for problem in problems[:20]:
        print(problem)
    if len(problems) > 20:
        print(f"... and {len(problems) - 20} more")
    print(f"{'NOT VALID' if problems else 'valid'}: {size['lines']} lines in {size['files']} files")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
