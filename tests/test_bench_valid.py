"""Tests for bench/valid.py, which agents use to check their own work."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestValid(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.workspace, self.tools = os.path.join(self.dir, "workspace"), os.path.join(self.dir, "tools")
        os.makedirs(self.workspace)
        os.makedirs(self.tools)
        for path in ("bench/valid.py", "bench/size.py", "tests/subset_rule.py"):
            shutil.copy(os.path.join(ROOT, path), self.tools)
        with open(os.path.join(self.tools, "valid.json"), "w") as f:
            json.dump({"workspace": self.workspace, "protected": ["test.sh"], "vendored": [],
                       "test_command": "sh test.sh"}, f)
        self.write("a.py", "import os, sys\n# a comment\nprint(1)\nprint(2)\n")
        self.write("b.py", "x = 1\n")
        self.write("test.sh", "grep -q 'print(1)' a.py\n")
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "original")

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.workspace, check=True)

    def write(self, name, text):
        with open(os.path.join(self.workspace, name), "w") as f:
            f.write(text)

    def check(self, *args):
        result = subprocess.run([sys.executable, os.path.join(self.tools, "valid.py"), *args],
                                capture_output=True, text=True)
        return result.returncode, result.stdout

    def test_deletions_are_valid(self):
        self.write("a.py", "import sys\nprint(1)\n")
        os.remove(os.path.join(self.workspace, "b.py"))
        self.write("build-output.txt", "not tracked\n")
        self.assertEqual(self.check("--test"), (0, "valid: 2 lines in 1 files\n"))

    def test_new_text_is_not_valid(self):
        self.write("a.py", "print(3)\n")
        code, output = self.check()
        self.assertEqual(code, 1)
        self.assertIn("a.py: line 1", output)

    def test_changed_tests_are_not_valid(self):
        self.write("test.sh", "")
        self.assertIn("test.sh: protected file was changed", self.check()[1])

    def test_failing_tests_are_only_reported_when_asked(self):
        self.write("a.py", "print(2)\n")
        self.assertEqual(self.check()[0], 0)
        self.assertIn("the tests fail", self.check("--test")[1])


if __name__ == "__main__":
    unittest.main()
