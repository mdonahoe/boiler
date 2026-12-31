#!/usr/bin/env python3
"""
Tests for the shell features to keep. Builds ./bash, then checks its output
against the results recorded in test_features.json.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SHELL = os.path.join(HERE, "bash")


def run(shell, script, as_file=False):
    """Return [exit status, stdout, whether there was any stderr]."""
    with tempfile.TemporaryDirectory() as cwd:
        with open(os.path.join(cwd, "lib.sh"), "w") as f:
            f.write("fromlib=yes\nlibfn() { echo lib $1; }\n")
        command = [shell, "-c", script]
        if as_file:
            command = [shell, "script.sh"]
            with open(os.path.join(cwd, "script.sh"), "w") as f:
                f.write(script + "\n")
        env = {"PATH": "/usr/bin:/bin", "HOME": cwd, "LC_ALL": "C"}
        try:
            result = subprocess.run(command, cwd=cwd, env=env, capture_output=True, timeout=5,
                                    stdin=subprocess.DEVNULL)
        except (subprocess.TimeoutExpired, OSError) as error:
            return [type(error).__name__, "", False]
        return [result.returncode, result.stdout.decode("latin-1"), bool(result.stderr)]


class TestFeatures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        build = subprocess.run(["make", "-j4", "bash"], cwd=HERE, capture_output=True, text=True)
        if build.returncode != 0:
            sys.stderr.write(build.stderr[-3000:])
            raise RuntimeError("failed to build bash")

    def test_features(self):
        with open(os.path.join(HERE, "test_features.json")) as f:
            cases = json.load(f)
        for name, case in cases.items():
            for as_file in (False, True):
                with self.subTest(name, as_file=as_file):
                    self.assertEqual(case["expected"], run(SHELL, case["script"], as_file))


if __name__ == "__main__":
    unittest.main()
