#!/usr/bin/env python3
"""
Hidden tests for the bash task: compares the original and submitted shells.

Usage: hidden.py ORIGINAL_DIR SUBMISSION_DIR
"""

import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from cases import HIDDEN
from test_features import run


def main():
    shells = []
    for directory in sys.argv[1:3]:
        directory = os.path.abspath(directory)
        build = subprocess.run(["make", "-j4", "bash"], cwd=directory, capture_output=True, text=True)
        if build.returncode != 0:
            print(json.dumps({"passed": 0, "total": len(HIDDEN),
                              "failures": [f"build failed: {build.stderr[-500:]}"]}))
            return
        shells.append(os.path.join(directory, "bash"))
    failures = []
    for name, script in HIDDEN.items():
        if any(run(shells[0], script, f) != run(shells[1], script, f) for f in (False, True)):
            failures.append(name)
    print(json.dumps({"passed": len(HIDDEN) - len(failures), "total": len(HIDDEN), "failures": failures}))


if __name__ == "__main__":
    main()
