#!/usr/bin/env python3
"""Builds ./jq, then checks how `jq .` formats some JSON."""

import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


def run(program, data):
    """Return [exit status, stdout, stderr] of `jq .`."""
    try:
        result = subprocess.run([program, "."], input=data, capture_output=True, timeout=10,
                                env={"PATH": "/usr/bin:/bin", "HOME": "/nonexistent", "LC_ALL": "C"})
    except (subprocess.TimeoutExpired, OSError) as error:
        return [type(error).__name__, b"", b""]
    return [result.returncode, result.stdout, result.stderr]


def build(directory):
    """Build jq in a directory. Returns what went wrong, if anything."""
    result = subprocess.run(["make", "-j4", "jq"], cwd=directory, capture_output=True, text=True)
    return result.stderr[-3000:] if result.returncode else ""


class TestFormat(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        errors = build(HERE)
        if errors:
            sys.stderr.write(errors)
            raise RuntimeError("failed to build jq")

    def check(self, data, expected, status=0):
        result = run(os.path.join(HERE, "jq"), data)
        self.assertEqual([status, expected], result[:2])
        self.assertEqual(status != 0, bool(result[2]))

    def test_nested(self):
        self.check(b'{"b":[1,2,{"c":null}],"a":{"x":true,"y":false},"e":[],"o":{}}',
                   b'{\n  "b": [\n    1,\n    2,\n    {\n      "c": null\n    }\n  ],\n'
                   b'  "a": {\n    "x": true,\n    "y": false\n  },\n  "e": [],\n  "o": {}\n}\n')

    def test_several_values(self):
        self.check(b'1 "two" [3]\nnull', b'1\n"two"\n[\n  3\n]\nnull\n')

    def test_numbers(self):
        self.check(b"[0,-0,1.50,1e3,100000000000000000000000001]",
                   b"[\n  0,\n  -0,\n  1.50,\n  1E+3,\n  100000000000000000000000001\n]\n")

    def test_strings(self):
        self.check(b'"a\\u00e9\\n\\t\\"\\\\ \\ud83d\\ude00"', '"a\u00e9\\n\\t\\"\\\\ \U0001f600"\n'.encode())

    def test_repeated_keys(self):
        self.check(b'{"a":1,"b":2,"a":3}', b'{\n  "a": 3,\n  "b": 2\n}\n')

    def test_empty_input(self):
        self.check(b"", b"")

    def test_error_after_output(self):
        self.check(b"[1]\n{oops}", b"[\n  1\n]\n", status=5)


if __name__ == "__main__":
    unittest.main()
