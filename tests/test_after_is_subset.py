#!/usr/bin/env python3
"""
Test that enforces after/ folder is a strict subset of before/ folder.

For each subrepo in example_repos/, after/ may only contain deletions from
before/. See subset_rule.py for the exact rule.
"""

import os
import sys
import tempfile
import unittest

BOILER_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BOILER_DIR)

from tests.subset_rule import check_file, check_tree


class AfterIsSubsetTest(unittest.TestCase):
    """Test that after/ is a subset of before/ for each example repo"""

    def test_after_is_subset_of_before(self):
        """Verify after/ folder only contains deletions from before/"""
        example_repos_dir = os.path.join(BOILER_DIR, "example_repos")
        checked = 0
        for name in sorted(os.listdir(example_repos_dir)):
            before_dir = os.path.join(example_repos_dir, name, "before")
            after_dir = os.path.join(example_repos_dir, name, "after")
            if not os.path.isdir(before_dir) or not os.path.isdir(after_dir):
                continue
            with self.subTest(repo=name):
                violations = check_tree(before_dir, after_dir)
                self.assertEqual([], violations, "\n" + "\n".join(violations))
            checked += 1
        self.assertGreater(checked, 0, "no example repos were checked")


class SubsetRuleTest(unittest.TestCase):
    """Test the rule itself"""

    def assert_allowed(self, before, after):
        self.assertIsNone(check_file(before.encode(), after.encode()))

    def assert_rejected(self, before, after):
        self.assertIsNotNone(check_file(before.encode(), after.encode()))

    def test_delete_whole_lines(self):
        self.assert_allowed("a = 1\nb = 2\nc = 3\n", "a = 1\nc = 3\n")

    def test_trim_within_a_line(self):
        self.assert_allowed("import critical, fluff1, fluff2\n", "import critical\n")
        self.assert_allowed("if (a || unwanted()) {\n", "if (a) {\n")

    def test_dedent(self):
        self.assert_allowed("if unwanted:\n    keep()\n", "keep()\n")

    def test_no_combining_characters_across_lines(self):
        self.assert_rejected("while (x)\n(n--)\n", "while (n--)\n")

    def test_no_joining_lines(self):
        self.assert_rejected("a = 1;\nb = 2;\n", "a = 1; b = 2;\n")

    def test_no_reordering(self):
        self.assert_rejected("first()\nsecond()\n", "second()\nfirst()\n")

    def test_no_reusing_a_line(self):
        self.assert_rejected("once()\n", "once()\nonce()\n")

    def test_binary_files_must_match(self):
        self.assertIsNone(check_file(b"\0ab", b"\0ab"))
        self.assertIsNotNone(check_file(b"\0ab", b"\0a"))

    def test_links(self):
        with tempfile.TemporaryDirectory() as root:
            before, after = os.path.join(root, "before"), os.path.join(root, "after")
            os.mkdir(before)
            os.mkdir(after)
            os.symlink("target", os.path.join(before, "link"))
            # The target may be deleted, but the link can't point elsewhere.
            os.symlink("target", os.path.join(after, "link"))
            self.assertEqual([], check_tree(before, after))
            os.remove(os.path.join(after, "link"))
            os.symlink("other", os.path.join(after, "link"))
            self.assertEqual(1, len(check_tree(before, after)))


if __name__ == "__main__":
    unittest.main()
