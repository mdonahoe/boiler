"""Tests for bench/judge.py, which decides whether boil helped."""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "bench"))

import judge


def run(task, arm, *commits):
    """A run with these commits: (minutes, cost, lines), or with a fourth value if it isn't valid."""
    points = [{"minutes": 0, "cost": 0, "lines": 1000, "good": True}]
    points += [{"minutes": c[0], "cost": c[1], "lines": c[2], "good": len(c) == 3} for c in commits]
    return {"task": task, "arm": arm, "points": points}


def round_of(advice, boil):
    return [run(t, arm, *commits) for t in "ab" for arm, commits in (("advice", advice), ("boil", boil)) for _ in range(4)]


class TestJudge(unittest.TestCase):
    def test_boil_wins_everything(self):
        found = judge.judge(round_of([(5, 50, 300), (9, 90, 100)], [(3, 20, 100), (8, 60, 50)]))
        self.assertEqual(found["pairs"], 32)
        self.assertEqual(found["wins"], {"cost": 32, "time": 32, "size": 32})
        self.assertEqual(found["verdict"], "clearly helps")
        # the target is 1.5 times the median of 50, 50, 50, 50, 100, 100, 100, 100
        self.assertEqual(found["targets"], {"a": 112.5, "b": 112.5})

    def test_equal_runs_are_ties(self):
        found = judge.judge(round_of([(5, 50, 100)], [(5, 50, 100)]))
        self.assertEqual(found["wins"], {"cost": 16, "time": 16, "size": 16})
        self.assertEqual(found["verdict"], "not shown")

    def test_cheaper_but_larger_is_not_enough(self):
        found = judge.judge(round_of([(9, 90, 100)], [(3, 20, 110)]))
        self.assertEqual(found["wins"], {"cost": 32, "time": 32, "size": 0})
        self.assertEqual(found["verdict"], "not shown")

    def test_cheaper_and_equal_helps(self):
        found = judge.judge(round_of([(9, 90, 100)], [(3, 20, 100)]))
        self.assertEqual(found["verdict"], "helps")

    def test_a_run_that_never_gets_there_loses(self):
        runs = round_of([(9, 90, 100)], [(3, 20, 400)])
        found = judge.judge(runs)
        self.assertEqual(found["targets"]["a"], 375)
        self.assertEqual(found["wins"], {"cost": 0, "time": 0, "size": 0})

    def test_neither_gets_there_is_a_tie(self):
        self.assertEqual(judge.wins([None], [None]), 0.5)

    def test_commits_that_are_not_valid_do_not_count(self):
        found = judge.judge(round_of([(9, 90, 100)], [(3, 20, 10, "invalid"), (10, 95, 100)]))
        self.assertEqual(found["wins"], {"cost": 0, "time": 0, "size": 16})

    def test_stopping_early(self):
        two_blocks = [run(t, arm, (5, 50, lines)) for t in "ab" for arm, lines in (("advice", 100), ("boil", 120)) for _ in range(2)]
        self.assertTrue(judge.judge(two_blocks, blocks=2)["stop"])
        two_blocks[2] = run("a", "boil", (5, 50, 90))
        self.assertFalse(judge.judge(two_blocks, blocks=2)["stop"])

    def test_refuses_a_round_with_missing_runs(self):
        with self.assertRaisesRegex(ValueError, "4 runs"):
            judge.judge(round_of([(9, 90, 100)], [(3, 20, 100)])[1:])

    def test_order_of_projects(self):
        names = ["x", "y", "z"]
        self.assertEqual(sorted(judge.order(names, "00")), names)
        self.assertEqual(judge.order(names, "00"), judge.order(names[::-1], "00"))


if __name__ == "__main__":
    unittest.main()
