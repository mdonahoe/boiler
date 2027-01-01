"""Tests for the cache in bench/bench.py."""

import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "bench"))

import bench


class TestCache(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        patch = mock.patch.object(bench, "CACHE_DIR", os.path.join(self.dir, "cache"))
        patch.start()
        self.addCleanup(patch.stop)
        self.made = 0

    def make(self, path):
        self.made += 1
        with open(os.path.join(path, "where"), "w") as f:
            f.write(path)

    def test_is_made_where_it_stays(self):
        """Some cases hold absolute paths, such as git's linked worktrees."""
        path = bench.cached("thing", self.make)
        with open(os.path.join(path, "where")) as f:
            self.assertEqual(f.read(), path)
        self.assertEqual(bench.cached("thing", self.make), path)
        self.assertEqual(self.made, 1)

    def test_starts_again_after_a_failure(self):
        def fail(path):
            self.make(path)
            raise RuntimeError("stopped half way")
        with self.assertRaises(RuntimeError):
            bench.cached("thing", fail)
        bench.cached("thing", self.make)
        self.assertEqual(self.made, 2)


if __name__ == "__main__":
    unittest.main()
