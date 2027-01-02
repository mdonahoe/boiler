#!/usr/bin/env python3
"""
Check that a reduced project still follows the benchmark's rules, and show its size.

It looks at the files that git tracks, as they are now, committed or not, and uses the
same code as the scoring. feature_check.py tells whether the features still work.

setup copies this next to the agent's other tools, with its settings in deletion_check.json.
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
from time_left import describe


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


def main():
    with open(os.path.join(HERE, "deletion_check.json")) as f:
        task = json.load(f)
    workspace = task["workspace"]
    before = original(workspace, HERE)
    with tempfile.TemporaryDirectory(prefix="valid_") as after:
        export(workspace, after)
        problems = check_tree(before, after)
        size = measure(after, task)
    for problem in problems[:20]:
        print(problem)
    if len(problems) > 20:
        print(f"... and {len(problems) - 20} more")
    print(f"{'NOT VALID' if problems else 'valid'}: {size['lines']} lines in {size['files']} files")
    print(describe())
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
