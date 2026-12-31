"""
The "deletions only" rule for boiled-down code.

A file is a valid subset of its original when every non-blank line in it can be
made from ONE original line by deleting characters, with lines kept in order
and each original line used at most once. So:

  - trimming inside a line is fine:   import a, b, c  ->  import a
  - dedenting is fine:                whitespace is ignored
  - joining two lines is not
  - building a line out of characters from several lines is not

Files may be deleted but never added or renamed. Binary files must be
unchanged.
"""

import os


def _is_subsequence(before, after):
    remaining = iter(before)
    return all(ch in remaining for ch in after)


def _visible_lines(data):
    """[(line number, line without whitespace)], skipping blank lines."""
    text = data.decode("latin-1")
    stripped = ((n, "".join(line.split())) for n, line in enumerate(text.split("\n"), 1))
    return [(n, line) for n, line in stripped if line]


def check_file(before, after):
    """Return None if `after` (bytes) is a subset of `before`, else a reason."""
    if before == after:
        return None
    if b"\0" in before or b"\0" in after:
        return "binary file was changed"

    # Matching each line to the earliest possible original line leaves the most
    # room for later lines, so if this fails then no other matching works.
    originals = iter(_visible_lines(before))
    for number, line in _visible_lines(after):
        if not any(_is_subsequence(original, line) for _, original in originals):
            shown = after.decode("latin-1").split("\n")[number - 1].strip()
            return (f"line {number} cannot be made by deleting from the remaining "
                    f"original lines (the edit may be earlier): {shown[:120]}")
    return None


def list_files(root):
    """Relative paths of all files under root, ignoring .git."""
    found = set()
    for directory, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d != ".git"]
        found.update(os.path.relpath(os.path.join(directory, n), root) for n in names)
    return found


def check_tree(before_dir, after_dir):
    """Return a list of violations; empty means after_dir is a valid subset."""
    before_files = list_files(before_dir)
    violations = []
    for path in sorted(list_files(after_dir)):
        if path not in before_files:
            violations.append(f"{path}: file does not exist in the original")
            continue
        before, after = os.path.join(before_dir, path), os.path.join(after_dir, path)
        if os.path.islink(before) or os.path.islink(after):
            # A link may stay after its target is deleted, but not be changed.
            same = os.path.islink(before) and os.path.islink(after) and os.readlink(before) == os.readlink(after)
            if not same:
                violations.append(f"{path}: link was changed")
            continue
        with open(before, "rb") as f:
            before = f.read()
        with open(after, "rb") as f:
            after = f.read()
        reason = check_file(before, after)
        if reason:
            violations.append(f"{path}: {reason}")
    return violations
