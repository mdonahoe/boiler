#!/usr/bin/env python3
"""
Checks `./sqlite3d FILE "SELECT * FROM t"` against the original program's output.

The databases are made here, with Python's own sqlite3 module. Expected output is
in test_select.json. `test_select.py --update` rewrites it from ./sqlite3d.
"""

import json
import os
import sqlite3
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
EXPECTED = os.path.join(HERE, "test_select.json")

# Each case is the SQL that makes a database, or bytes to put in the file, or
# None for a file that isn't there.
CASES = {
    "simple": "CREATE TABLE t(a, b); INSERT INTO t VALUES(1, 'one'), (2, 'two'), (NULL, 2.5);",
    "types": "CREATE TABLE t(id INTEGER PRIMARY KEY, x REAL, s TEXT, b BLOB);"
             "INSERT INTO t VALUES(7, 1e100, 'caf\u00e9', x'414243'), (9, -0.1, '', NULL), (-3, 3, 'a|b\"c', x'');",
    "many rows": "CREATE TABLE t(n, s); WITH RECURSIVE c(i) AS (SELECT 1 UNION ALL SELECT i+1 FROM c WHERE i<2000)"
                 "INSERT INTO t SELECT i*i, 'row ' || i FROM c;",
    "long value": "CREATE TABLE t(s); INSERT INTO t VALUES(replace(hex(zeroblob(9000)), '00', 'xyz'));",
    "other things": "CREATE TABLE u(a UNIQUE, b); CREATE TABLE T(a, b DEFAULT 5); CREATE INDEX i ON t(b);"
                    "CREATE VIEW v AS SELECT a FROM u; INSERT INTO t(a) VALUES('x'), ('y');",
    "no rows": "CREATE TABLE t(a);",
    "no table": "CREATE TABLE u(a);",
    "not a database": b"This is a text file, not a database.\n" * 40,
    "missing": None,
}


def create(path, case):
    if isinstance(case, bytes):
        with open(path, "wb") as f:
            f.write(case)
    elif case is not None:
        db = sqlite3.connect(path, isolation_level=None)
        db.executescript(case)
        db.close()


def build(directory):
    """Return what make printed if it fails."""
    result = subprocess.run(["make", "-j4", "sqlite3d"], cwd=directory, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return None if result.returncode == 0 else result.stdout.decode(errors="replace")


def run(program, directory, name):
    """Return the output, messages and exit status for the database directory/name."""
    try:
        result = subprocess.run([program, name, "SELECT * FROM t"], cwd=directory, stdin=subprocess.DEVNULL,
                                capture_output=True, timeout=20, env={"HOME": "/nonexistent", "PATH": os.environ["PATH"]})
    except subprocess.TimeoutExpired:
        return ["timed out", "", 0]
    return [result.stdout.decode("latin-1"), result.stderr.decode("latin-1"), result.returncode]


def main():
    errors = build(HERE)
    if errors:
        sys.exit("make sqlite3d failed:\n" + errors[-2000:])
    found = {}
    with tempfile.TemporaryDirectory() as tmp:
        for name, case in CASES.items():
            create(os.path.join(tmp, "test.db"), case)
            found[name] = run(os.path.join(HERE, "sqlite3d"), tmp, "test.db")
            if os.path.exists(os.path.join(tmp, "test.db")):
                os.remove(os.path.join(tmp, "test.db"))
    if "--update" in sys.argv:
        with open(EXPECTED, "w") as f:
            json.dump(found, f, indent=1)
            f.write("\n")
        return
    with open(EXPECTED) as f:
        expected = json.load(f)
    failed = [name for name in CASES if found[name] != expected[name]]
    for name in failed:
        print(f"FAIL {name}\n  expected {str(expected[name])[:300]}\n  got      {str(found[name])[:300]}")
    print(f"{len(CASES) - len(failed)} of {len(CASES)} passed")
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()
