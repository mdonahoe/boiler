"""Tests for what bench/ gives agents to check their own work."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestChecks(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.workspace, self.tools = os.path.join(self.dir, "workspace"), os.path.join(self.dir, "tools")
        os.makedirs(self.workspace)
        os.makedirs(self.tools)
        for path in ("bench/deletion_check.py", "bench/size.py", "bench/time_left.py", "tests/subset_rule.py"):
            shutil.copy(os.path.join(ROOT, path), self.tools)
        with open(os.path.join(self.tools, "deletion_check.json"), "w") as f:
            json.dump({"workspace": self.workspace, "vendored": []}, f)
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

    def run_tool(self, name, *args):
        result = subprocess.run([sys.executable, os.path.join(self.tools, name), *args], cwd=self.workspace,
                                capture_output=True, text=True)
        return result.returncode, result.stdout

    def test_deletions_are_valid(self):
        self.write("a.py", "import sys\nprint(1)\n")
        os.remove(os.path.join(self.workspace, "b.py"))
        os.remove(os.path.join(self.workspace, "test.sh"))
        self.write("build-output.txt", "not tracked\n")
        self.assertEqual(self.run_tool("deletion_check.py"), (0, "valid: 2 lines in 1 files\nThe clock hasn't started\n"))

    def test_new_text_is_not_valid(self):
        self.write("a.py", "print(3)\n")
        code, output = self.run_tool("deletion_check.py")
        self.assertEqual(code, 1)
        self.assertIn("a.py: line 1", output)

    def test_time_left(self):
        with open(os.path.join(self.tools, "clock.json"), "w") as f:
            json.dump({"start": time.time() - 60, "minutes": 15}, f)
        self.assertRegex(self.run_tool("time_left.py")[1], "^Time left: (14m 00|13m 5.)s of 15m$")
        with open(os.path.join(self.tools, "clock.json"), "w") as f:
            json.dump({"start": time.time() - 1000, "minutes": 15}, f)
        self.assertIn("Time is up", self.run_tool("time_left.py")[1])

    def test_functional_check(self):
        with open(os.path.join(self.tools, "cases.py"), "w") as f:
            f.write(CASES)
        shutil.copy(os.path.join(ROOT, "bench", "feature_check.py"), self.tools)
        sys.path.insert(0, self.tools)
        self.addCleanup(sys.path.remove, self.tools)
        import cases
        import feature_check as check
        self.write("prog", "#!/bin/sh\nread x\n[ $x = loop ] && sleep 60\necho got $x\n[ $x != 2 ]\n")
        os.chmod(os.path.join(self.workspace, "prog"), 0o755)
        self.git("add", "prog")
        check.prepare(cases, "check", os.path.join(self.workspace, "prog"), self.tools)
        self.assertEqual(self.run_tool("feature_check.py"), (0, "3 of 3 cases pass\nThe clock hasn't started\n"))
        self.assertEqual(self.run_tool("feature_check.py", "--stop"), (0, ""))

        self.write("prog", "#!/bin/sh\nread x\necho got $x\n")
        code, output = self.run_tool("feature_check.py", "--clean")
        self.assertEqual(code, 1)
        self.assertIn("FAIL cases/001-two: exit status 0, not 1", output)
        self.assertIn("2 of 3 cases pass", output)
        os.remove(os.path.join(self.workspace, "prog"))
        self.assertIn("The build failed", self.run_tool("feature_check.py")[1])

    def prepare_program(self, text):
        """Install the feature check for a program, which passes as it is now."""
        with open(os.path.join(self.tools, "cases.py"), "w") as f:
            f.write(CASES)
        shutil.copy(os.path.join(ROOT, "bench", "feature_check.py"), self.tools)
        self.write("prog", text)
        os.chmod(os.path.join(self.workspace, "prog"), 0o755)
        self.git("add", "prog")
        code = "import cases, feature_check, sys; feature_check.prepare(cases, 'check', sys.argv[1], sys.argv[2])"
        subprocess.run([sys.executable, "-c", code, os.path.join(self.workspace, "prog"), self.tools], cwd=self.tools, check=True)

    def test_a_program_that_fails_only_sometimes(self):
        self.prepare_program("#!/bin/sh\nread x\necho got $x\n")
        # It fails the third time it sees each input.
        count = os.path.join(self.dir, "count")
        self.write("prog", f"#!/bin/sh\nread x\necho >> {count}$x\n[ $(wc -l < {count}$x) = 3 ] && exit 9\necho got $x\n")
        code, output = self.run_tool("feature_check.py")
        self.assertEqual(code, 1)
        self.assertIn("0 of 3 cases pass", output)

    def test_nothing_is_left_running(self):
        self.prepare_program("#!/bin/sh\nread x\necho got $x\n")
        self.write("prog", "#!/bin/sh\nread x\nsleep 61.25 &\nsleep 61.25\n")
        self.assertEqual(self.run_tool("feature_check.py", "--stop")[0], 1)
        self.assertNotIn("sleep 61.25", subprocess.check_output(["ps", "-eo", "args"], text=True))


CASES = '''
import os
PROGRAM, BUILD, MESSAGES, COPY = "prog", ["true"], "exact", False

def cases(kind):
    return [("one", "1"), ("two", "2"), ("three", "3")]

def write(path, data):
    with open(os.path.join(path, "input"), "w") as f:
        f.write(data)

def command(program, path):
    return [program], path, os.path.join(path, "input")
'''


if __name__ == "__main__":
    unittest.main()
