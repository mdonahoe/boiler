"""Counts the lines of code and files left, for scoring and for valid.py."""

import fnmatch
import os
import re

try:
    from subset_rule import list_files
except ImportError:  # in the boiler repository
    from tests.subset_rule import list_files

C_LIKE = {".c", ".h", ".cc", ".cpp", ".hpp", ".rs", ".js", ".ts", ".go", ".java", ".swift", ".zig"}
HASH_LIKE = {".py", ".sh", ".mk", ".cmake", ".toml", ".yml", ".yaml", ".nix", ".rb"}
HASH_NAMES = {"Makefile", "CMakeLists.txt", "Dockerfile"}
# Not code: neither helps nor hurts the line count, but still counts as files.
NOT_CODE = {".md", ".txt", ".log", ".json", ".lock", ".svg", ".html", ".css"}

# Strings come first so that a comment marker inside one is left alone.
C_COMMENTS = re.compile(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|//[^\n]*|/\*.*?\*/', re.S)
HASH_COMMENTS = re.compile(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|(?:^|(?<=\s))#[^\n]*', re.M)


def count_code_lines(path, c_like=(), hash_like=()):
    """Lines that are neither blank nor only a comment. c_like and hash_like are extra extensions."""
    name, ext = os.path.basename(path), os.path.splitext(path)[1]
    if os.path.islink(path) or (ext in NOT_CODE and name not in HASH_NAMES):
        return 0
    with open(path, "rb") as f:
        data = f.read()
    if b"\0" in data:
        return 0
    text = data.decode("latin-1")

    def drop_comment(match):
        found = match.group(0)
        return "\n" * found.count("\n") if found[0] in "/#" else found

    if ext in C_LIKE or ext in c_like:
        text = C_COMMENTS.sub(drop_comment, text)
    elif ext in HASH_LIKE or ext in hash_like or name in HASH_NAMES:
        text = HASH_COMMENTS.sub(drop_comment, text)
    return sum(1 for line in text.split("\n") if line.strip())


def measure(directory, task):
    """Size of the code, with tests and vendored code kept out of the headline."""
    result = {"lines": 0, "files": 0, "vendored_lines": 0, "vendored_files": 0}
    for path in list_files(directory):
        if path in task["protected"]:
            continue
        prefix = "vendored_" if any(fnmatch.fnmatch(path, p) for p in task["vendored"]) else ""
        result[prefix + "files"] += 1
        result[prefix + "lines"] += count_code_lines(
            os.path.join(directory, path), task.get("c_like", ()), task.get("hash_like", ()))
    return result
