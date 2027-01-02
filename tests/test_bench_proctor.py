"""Tests for the parts of bench/proctor.py that could lose work or leak something."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "bench"))

import proctor


class TestProctor(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)

    def write(self, name, text):
        path = os.path.join(self.dir, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)
        return path

    def test_hides_only_what_the_remote_has(self):
        remote, repo = os.path.join(self.dir, "remote"), os.path.join(self.dir, "repo")

        def git(*args):
            subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args], cwd=repo, check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(["git", "init", "-q", "--bare", remote], check=True)
        subprocess.run(["git", "init", "-q", "-b", "work", repo], check=True)
        self.write("repo/a", "1\n")
        git("add", "a")
        git("commit", "-qm", "one")
        git("remote", "add", "origin", remote)
        with mock.patch.object(proctor, "BOILER_DIR", repo):
            with self.assertRaisesRegex(SystemExit, "aren't pushed"):
                proctor.remote_copy()
            git("push", "-q", "origin", "work")
            address, branch, commit = proctor.remote_copy()
            self.assertEqual((address, branch), (remote, "work"))
            self.write("repo/new", "not committed\n")
            with self.assertRaisesRegex(SystemExit, "aren't committed"):
                proctor.remote_copy()
        proctor.empty(repo)
        self.assertEqual(os.listdir(repo), [])
        subprocess.run(["git", "clone", "-q", "--branch", branch, address, repo], check=True)
        self.assertEqual(subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip(), commit)

    def test_empty_does_not_follow_links(self):
        kept = self.write("outside/kept", "x")
        os.makedirs(os.path.join(self.dir, "folder"))
        os.symlink(os.path.dirname(kept), os.path.join(self.dir, "folder", "link"))
        proctor.empty(os.path.join(self.dir, "folder"))
        self.assertTrue(os.path.exists(kept))

    def test_stops_only_the_runs_own_programs(self):
        run, other = os.path.join(self.dir, "run"), os.path.join(self.dir, "run2")
        os.makedirs(os.path.join(run, "tools"))
        os.makedirs(other)
        ours = subprocess.Popen(["sleep", "60"], cwd=os.path.join(run, "tools"))
        theirs = subprocess.Popen(["sleep", "60"], cwd=other)
        try:
            self.assertEqual(proctor.stop_leftovers(run), ["sleep 60"])
            self.assertNotEqual(ours.wait(5), 0)
            self.assertIsNone(theirs.poll())
        finally:
            for process in (ours, theirs):
                process.kill()
                process.wait()

    def test_finds_the_report_and_the_agents_scripts(self):
        def event(*blocks):
            return json.dumps({"type": "assistant", "message": {"content": list(blocks)}}) + "\n"
        path = self.write("t.jsonl", event(
            {"type": "tool_use", "name": "Bash", "input": {"command": "cat > /x/tools/gc.py <<'E'\n1\nE\ncat > /x/feature_check.py <<E\nE"}},
            {"type": "tool_use", "name": "Write", "input": {"file_path": "/x/tools/cov.py", "content": "2"}},
            {"type": "tool_use", "name": "Write", "input": {"file_path": "/x/workspace/main.c", "content": "3"}},
        ) + event({"type": "tool_use", "name": "SubagentHandback", "input": {"message": "All done."}}))
        report, names = proctor.read_transcript(path)
        self.assertEqual((report, names), ("All done.", {"gc.py", "cov.py", "main.c"}))
        for name in ("gc.py", "main.c", "cases/1/cov.py"):
            self.write("tools/" + name, "")
        scripts = os.path.join(self.dir, "scripts")
        proctor.copy_scripts(os.path.join(self.dir, "tools"), names, {"main.c"}, scripts)
        self.assertEqual(os.listdir(scripts), ["gc.py"])

    def test_points_out_addresses_and_keys(self):
        self.write("out/a.py", "x = 1\nmail = 'someone@example.com'\n")
        self.write("out/b.py", "bench@example.invalid\n")
        self.write("out/original-licenses/COPYING", "author@example.com\n")
        self.assertEqual(proctor.find_private(os.path.join(self.dir, "out")), ["a.py:2"])


if __name__ == "__main__":
    unittest.main()
