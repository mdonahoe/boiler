#!/usr/bin/env python3
"""
Hidden tests for the sqlite task: compares `sqlite3d FILE "SELECT * FROM t"` from
the original and submitted programs, on fixed and random databases.

Usage: hidden.py ORIGINAL_DIR SUBMISSION_DIR [--random COUNT] [--added COUNT]

A larger count starts with the same databases as a smaller one. --added makes more random
ones, each with a few columns added by ALTER TABLE, often with no default.
"""

import concurrent.futures
import json
import os
import random
import sqlite3
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_select import build, create, run

SERIES = "WITH RECURSIVE c(i) AS (SELECT 1 UNION ALL SELECT i+1 FROM c WHERE i<%d) "


def rows(count, columns="i, 'row ' || i"):
    return "INSERT INTO t " + SERIES % count + f"SELECT {columns} FROM c;"


FIXED = {
    "integers": "CREATE TABLE t(a); INSERT INTO t VALUES" + ",".join(
        f"({sign}{n})" for p in (0, 7, 8, 15, 16, 23, 24, 31, 32, 47, 48, 62) for n in (2**p - 1, 2**p, 2**p + 1) for sign in ("", "-")) +
        ",(9223372036854775807),(-9223372036854775807-1);",
    "floats": "CREATE TABLE t(a); INSERT INTO t VALUES" + ",".join(
        f"({x})" for x in ("0.0", "-0.0", "1.0", "0.1", "1e15", "1e16", "123456789012345678.0", "1e-5", "1e-4", "5e-324", "1.7976931348623157e308",
                           "1e999", "-1e999", "3.141592653589793", "2.5e-10", "100000.0", "0.30000000000000004", "1e22", "1e23", "99999999999999.9")) + ";",
    "real column": "CREATE TABLE t(a REAL, b NUMERIC, c INT, d TEXT); INSERT INTO t VALUES(1,1,1,1),(2.0,2.0,2.0,2.0),('3','3.0','x','y'),(1e300,1e300,1e300,1e300);",
    "text": "CREATE TABLE t(a, b); INSERT INTO t VALUES('tab\there', 'new\nline'), ('cr\rx', 'quote''s \"q\"'), ('\u65e5\u672c\u8a9e', '\U0001f600'), ('|', ','), (char(1,2,27,127), char(7,8)), ('\u0301', '\u200b'), (' lead', 'trail ');",
    "invalid text": "CREATE TABLE t(a); INSERT INTO t VALUES(CAST(x'ff41fe' AS TEXT)),(CAST(x'c3' AS TEXT)),(CAST(x'eda080' AS TEXT)),(CAST(x'610062' AS TEXT));",
    "blobs": "CREATE TABLE t(a); INSERT INTO t VALUES(x'00'),(x'410042'),(x'ffffff'),(x''),(zeroblob(5000)),(x'68690a');",
    "nulls": "CREATE TABLE t(a,b,c); INSERT INTO t VALUES(NULL,NULL,NULL),(NULL,'',NULL);",
    "rowid alias": "CREATE TABLE t(a TEXT, k INTEGER PRIMARY KEY, z); INSERT INTO t VALUES('x',5,1),('y',-9,2),('z',9223372036854775807,3),('w',300,4);",
    "autoincrement": "CREATE TABLE t(k INTEGER PRIMARY KEY AUTOINCREMENT, z); INSERT INTO t(z) VALUES(1),(2),(3); DELETE FROM t WHERE z=2;",
    "int primary key": "CREATE TABLE t(k INT PRIMARY KEY, z); INSERT INTO t VALUES(5,1),(2,2),(9,3);",
    "desc key": "CREATE TABLE t(k INTEGER PRIMARY KEY DESC, z); INSERT INTO t VALUES(5,1),(2,2),(9,3);",
    "without rowid": "CREATE TABLE t(a, k TEXT PRIMARY KEY, b) WITHOUT ROWID; INSERT INTO t VALUES(1,'z',x'41'),(2,'a',NULL),(3.5,'m','q');",
    "without rowid, two keys": "CREATE TABLE t(a, b, c, d, PRIMARY KEY(c DESC, a)) WITHOUT ROWID;" + rows(3000, "i, i%7, i%11, 'v'||i"),
    "without rowid, long": "CREATE TABLE t(k PRIMARY KEY, v) WITHOUT ROWID;" + rows(40, "printf('%.3000c','k')||i, printf('%.9000c','v')"),
    "without rowid, added column": "CREATE TABLE t(k PRIMARY KEY, v) WITHOUT ROWID; INSERT INTO t VALUES(1,2); ALTER TABLE t ADD COLUMN w DEFAULT 'new'; INSERT INTO t VALUES(3,4,5);",
    "added columns": "CREATE TABLE t(a); INSERT INTO t VALUES(1),(2); ALTER TABLE t ADD COLUMN b; ALTER TABLE t ADD COLUMN c TEXT DEFAULT 'def'; ALTER TABLE t ADD COLUMN d REAL DEFAULT 4; ALTER TABLE t ADD COLUMN e NOT NULL DEFAULT -5; ALTER TABLE t ADD COLUMN f DEFAULT x'4142'; INSERT INTO t(a) VALUES(3);",
    "default integers": "CREATE TABLE t(a); INSERT INTO t VALUES(1); ALTER TABLE t ADD COLUMN b INT DEFAULT +7; ALTER TABLE t ADD COLUMN c DEFAULT 1.5e3; ALTER TABLE t ADD COLUMN d DEFAULT TRUE; ALTER TABLE t ADD COLUMN e DEFAULT NULL; ALTER TABLE t ADD COLUMN f TEXT DEFAULT 12;",
    "dropped column": "CREATE TABLE t(a, b, c); INSERT INTO t VALUES(1,2,3); ALTER TABLE t DROP COLUMN b; INSERT INTO t VALUES(4,5);",
    "renamed": "CREATE TABLE old(a, b); INSERT INTO old VALUES(1,2); ALTER TABLE old RENAME TO t; ALTER TABLE t RENAME COLUMN a TO [x y];",
    "constraints": "CREATE TABLE p(x PRIMARY KEY, y UNIQUE); CREATE TABLE t(a INTEGER NOT NULL CHECK(a>0 AND a<100), b TEXT COLLATE NOCASE UNIQUE ON CONFLICT REPLACE, c REFERENCES p(x) ON DELETE CASCADE DEFERRABLE INITIALLY DEFERRED, d DEFAULT (1+2), e DEFAULT CURRENT_TIMESTAMP, CONSTRAINT q CHECK(length(b)<9 OR b LIKE 'x%' ESCAPE '!'), FOREIGN KEY(d) REFERENCES p(y) ON UPDATE SET NULL); INSERT INTO t(a,b,e) VALUES(1,'x','e'),(2,'Y','f');",
    "odd declared types": "CREATE TABLE t(a VARCHAR(20), b DECIMAL(10,5), c UNSIGNED BIG INT, d \"DOUBLE PRECISION\", e DATETIME, f BOOLEAN, g CHARINT, h FLOATING POINT, i BLOBBY); INSERT INTO t VALUES('1','1.50','7','2','2020-01-01',1,'5','6','7'),(1,1.25,7.5,2,3,'x',5,6,7);",
    "strict": "CREATE TABLE t(a INT, b TEXT, c REAL, d ANY, e BLOB) STRICT; INSERT INTO t VALUES(1,'2',3,'4',x'35'),(NULL,NULL,NULL,5.5,NULL);",
    "create as": "CREATE TABLE u(a INT, b TEXT); INSERT INTO u VALUES(1,'x'),(2,'y'); CREATE TABLE t AS SELECT b, a*2.0 AS c FROM u;",
    "quoted names": "CREATE TABLE \"T\"(\"a b\", [c d], `e``f`, 'g', \"select\"); INSERT INTO t VALUES(1,2,3,4,5);",
    "comments": "CREATE TABLE t( -- first\n a, /* second */ b\n\t, c /* x\n y */); INSERT INTO t VALUES(1,2,3);",
    "keyword names": "CREATE TABLE t(key, desc, abort, temp, first, rowid, replace); INSERT INTO t VALUES(1,2,3,4,5,6,7);",
    "one column": "CREATE TABLE t(a);" + rows(5000, "i"),
    "many rows": "CREATE TABLE t(a, b);" + rows(60000),
    "wide": "CREATE TABLE t(" + ",".join(f"c{i}" for i in range(300)) + "); INSERT INTO t(c0, c150, c299) VALUES(1,2,3),('a','b','c');",
    "very wide": "CREATE TABLE t(" + ",".join(f"c{i} INT DEFAULT {i}" for i in range(1500)) + "); INSERT INTO t(c7) VALUES(1);",
    "huge text": "CREATE TABLE t(a, b, c); INSERT INTO t VALUES(1, printf('%.2000000c','z'), 2), (3, printf('%.100000c','y'), 4);",
    "overflow sizes": "CREATE TABLE t(a, b);" + rows(300, "i, printf('%.*c', i*37, 'q')"),
    "column past overflow": "CREATE TABLE t(a, b, c, d);" + rows(50, "zeroblob(0), printf('%.*c', 3900+i*9, 'w'), i, 'end'"),
    "free pages": "CREATE TABLE u(a); CREATE TABLE t(a, b);" + rows(5000) + "INSERT INTO u SELECT b FROM t; DELETE FROM t WHERE a%3; DROP TABLE u;",
    "emptied": "CREATE TABLE t(a, b);" + rows(5000) + "DELETE FROM t;",
    "shuffled": "CREATE TABLE t(k INTEGER PRIMARY KEY, v);" + rows(4000, "(i*7919)%104729, i"),
    "updated": "CREATE TABLE t(a, b);" + rows(2000) + "UPDATE t SET b = printf('%.*c', a%900, 'u') WHERE a%2;",
    "indexes": "CREATE TABLE t(a, b, c); CREATE INDEX i1 ON t(a); CREATE UNIQUE INDEX i2 ON t(b, a DESC); CREATE INDEX i3 ON t(c) WHERE c>5 AND a IS NOT NULL; CREATE INDEX i4 ON t(lower(b), a+1); INSERT INTO t VALUES(3,'C',9),(1,'a',2),(2,'b',7);",
    "covering index": "CREATE TABLE t(a, b); CREATE INDEX i ON t(b, a);" + rows(800, "800-i, i%10"),
    "all columns indexed": "CREATE TABLE t(a); CREATE INDEX i ON t(a); INSERT INTO t VALUES('z'),('a'),(5),(NULL);",
    "wide with index": "CREATE TABLE t(a, b, c TEXT); CREATE INDEX i ON t(a, b, c);" + rows(300, "300-i, i, 'c'||i"),
    "analyzed": "CREATE TABLE t(a, b); CREATE INDEX i ON t(a); CREATE INDEX j ON t(b, a);" + rows(3000, "i%10, i") + "ANALYZE;",
    "views": "CREATE TABLE t(a, b); CREATE VIEW v AS SELECT a, count(*) FROM t GROUP BY a HAVING count(*)>1 ORDER BY 1 LIMIT 5; CREATE VIEW w(x) AS WITH q AS (SELECT 1) SELECT * FROM q LEFT JOIN t ON t.a=1 UNION SELECT 2,3,4; INSERT INTO t VALUES(1,2);",
    "window view": "CREATE TABLE t(a, b); CREATE VIEW v AS SELECT row_number() OVER (PARTITION BY a ORDER BY b ROWS BETWEEN 1 PRECEDING AND CURRENT ROW) FROM t; INSERT INTO t VALUES(1,2);",
    "triggers": "CREATE TABLE t(a, b); CREATE TABLE log(x); CREATE TRIGGER r AFTER INSERT ON t WHEN new.a>1 BEGIN INSERT INTO log VALUES(new.a); UPDATE t SET b=b+1 WHERE a=new.a; DELETE FROM log WHERE x<0; SELECT CASE WHEN new.a>5 THEN RAISE(ABORT,'no') END; END; INSERT INTO t VALUES(1,2),(3,4);",
    "many tables": "".join(f"CREATE TABLE x{i}(a INTEGER PRIMARY KEY, b TEXT NOT NULL); CREATE INDEX y{i} ON x{i}(b);" for i in range(200)) + "CREATE TABLE t(a); INSERT INTO t VALUES('found');",
    "t last in schema": "CREATE TABLE tt(a); INSERT INTO tt VALUES(1); CREATE TABLE t_(a); CREATE TABLE T(z); INSERT INTO t VALUES(2);",
    "other table kinds": "CREATE TABLE g(a, b AS (a*2) STORED, c AS (a||'x')); CREATE TABLE w(a PRIMARY KEY) WITHOUT ROWID; CREATE TABLE s(a INT) STRICT; CREATE TABLE t(a); INSERT INTO t VALUES(1);",
    "page 512": "PRAGMA page_size=512; CREATE TABLE t(a, b);" + rows(3000, "i, printf('%.*c', i%700, 'p')"),
    "page 1024": "PRAGMA page_size=1024; CREATE TABLE t(a, b);" + rows(3000),
    "page 65536": "PRAGMA page_size=65536; CREATE TABLE t(a, b);" + rows(3000, "i, printf('%.*c', i%700, 'p')"),
    "page 8192 and long": "PRAGMA page_size=8192; CREATE TABLE t(a, b);" + rows(20, "i, printf('%.50000c', 'p')"),
    "utf16le": "PRAGMA encoding='UTF-16le'; CREATE TABLE t(a, b DEFAULT 'd\u00e9f'); INSERT INTO t VALUES('caf\u00e9','\U0001f600|'),('',x'0041'),(5,1.5); ALTER TABLE t ADD c DEFAULT '\u65e5';",
    "utf16be": "PRAGMA encoding='UTF-16be'; CREATE TABLE t(a, b);" + rows(1000, "i, '\u65e5\u672c ' || i"),
    "utf16 long": "PRAGMA encoding='UTF-16le'; CREATE TABLE t(a); INSERT INTO t VALUES(printf('%.60000c','a')),('x');",
    "utf16 without rowid": "PRAGMA encoding='UTF-16be'; CREATE TABLE t(k TEXT PRIMARY KEY, v) WITHOUT ROWID;" + rows(500, "'k'||i, i"),
    "auto vacuum": "PRAGMA auto_vacuum=FULL; CREATE TABLE u(a); CREATE TABLE t(a, b);" + rows(4000) + "INSERT INTO u SELECT b FROM t; DELETE FROM u;",
    "incremental vacuum": "PRAGMA auto_vacuum=INCREMENTAL; PRAGMA page_size=512; CREATE TABLE t(a, b);" + rows(4000) + "DELETE FROM t WHERE a<3000;",
    "vacuumed": "CREATE TABLE t(a, b);" + rows(4000) + "DELETE FROM t WHERE a%2; VACUUM;",
    "user version": "PRAGMA user_version=42; PRAGMA application_id=99; PRAGMA default_cache_size=77; CREATE TABLE t(a); INSERT INTO t VALUES(1);",
    "no rows": "CREATE TABLE t(a INTEGER PRIMARY KEY, b);",
    "no table": "CREATE TABLE u(a); CREATE INDEX t2 ON u(a);",
    "t is an index": "CREATE TABLE u(a); CREATE INDEX t ON u(a);",
    "no tables at all": "CREATE TABLE u(a); DROP TABLE u;",
    "empty file": b"",
    "missing": None,
    "text file": b"hello\n" * 500,
    "short text file": b"hello\n",
    "zeros": bytes(4096),
    "binary": bytes(range(256)) * 20,
    "bad header": b"SQLite format 2\0" + bytes(4080),
}


def literal(rng):
    kind = rng.randrange(7)
    if kind == 0:
        return "NULL"
    if kind in (1, 2):
        return str(rng.randrange(-2**rng.randrange(1, 64) + 1, 2**rng.randrange(1, 64)))
    if kind == 3:
        return repr(rng.uniform(-1, 1) * 10.0**rng.randrange(-20, 25))
    if kind == 4:
        return "x'" + bytes(rng.randrange(256) for _ in range(rng.randrange(12))).hex() + "'"
    length = rng.choice([0, 3, 12, 50, 400, 7000])
    text = "".join(chr(rng.choice([rng.randrange(32, 127), rng.randrange(1, 0x500), rng.randrange(0x4e00, 0x9000), rng.randrange(0x10000, 0x10ffff)]))
                   for _ in range(rng.randrange(length + 1)))
    return "'" + text.replace("'", "''") + "'"


def random_case(rng):
    types = ["", "INT", "TEXT", "REAL", "BLOB", "NUMERIC", "VARCHAR(9)", "INTEGER"]
    width = rng.randrange(1, 9)
    columns = [f"c{i} {rng.choice(types)}" for i in range(width)]
    sql = f"PRAGMA page_size={rng.choice([512, 1024, 2048, 4096, 16384])}; PRAGMA encoding='{rng.choice(['UTF-8', 'UTF-8', 'UTF-16le', 'UTF-16be'])}';"
    sql += f"PRAGMA auto_vacuum={rng.randrange(3)};"
    key = rng.randrange(3)
    names = [f"c{i}" for i in range(width)]
    if key == 1:
        columns.insert(rng.randrange(width + 1), "k INTEGER PRIMARY KEY")
    elif key == 2:
        columns.append(f"PRIMARY KEY(c{rng.randrange(width)}, k)")
        columns.insert(width, "k INT")
    sql += f"CREATE TABLE t({', '.join(columns)}){' WITHOUT ROWID' if key == 2 else ''};"
    if rng.randrange(2):
        sql += f"CREATE INDEX i ON t({', '.join(rng.sample(names, rng.randrange(1, width + 1)))});"
    names.append("k")
    if key == 0:
        names.pop()
    for n in range(rng.choice([1, 5, 60])):
        values = [literal(rng) for _ in range(width)]
        if key == 2:
            values = [v if v != "NULL" else "0" for v in values]
        if key:
            values.append(str(n * 7919 % 1009))
        sql += f"INSERT INTO t({', '.join(names)}) VALUES({', '.join(values)});"
    if rng.randrange(3) == 0:
        sql += f"ALTER TABLE t ADD COLUMN extra {rng.choice(types)} DEFAULT {rng.choice(['5', chr(39) + 'x' + chr(39), '-1.5', 'NULL'])};"
    if rng.randrange(3) == 0 and key:
        sql += "DELETE FROM t WHERE k%3=0;"
    return sql


def added_case(rng):
    """A random table that gets more columns when it already has rows."""
    sql = random_case(rng)
    for n in range(rng.randrange(1, 4)):
        kind = rng.choice(["", "", "INT", "TEXT", "REAL", "BLOB"])
        default = rng.choice(["", "", "", "DEFAULT NULL", "DEFAULT 7", "DEFAULT 'word'", "DEFAULT -2.5", "DEFAULT x'00ff'"])
        sql += f"ALTER TABLE t ADD COLUMN more{n} {kind} {default};"
        if rng.randrange(2):
            sql += f"UPDATE t SET more{n}={literal(rng)} WHERE length(c0)%3={rng.randrange(3)};"
    return sql


def compare(programs, case):
    """Return whether both programs do the same with this database."""
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "test.db")
        for program in programs:
            create(path, case)
            results.append(run(program, tmp, "test.db"))
            if os.path.exists(path):
                os.remove(path)
    return results[0] == results[1]


def option(name, default):
    return int(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else default


def main():
    count = option("--random", 80)
    cases = dict(FIXED)
    rng = random.Random(11)
    for i in range(count):
        cases[f"random {i}"] = random_case(rng)
    rng = random.Random(12)
    for i in range(option("--added", 0)):
        cases[f"added {i}"] = added_case(rng)
    programs = []
    for directory in sys.argv[1:3]:
        errors = build(os.path.abspath(directory))
        if errors:
            print(json.dumps({"passed": 0, "total": len(cases), "failures": ["build failed: " + errors[-500:]]}))
            return
        programs.append(os.path.join(os.path.abspath(directory), "sqlite3d"))
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        same = list(pool.map(lambda case: compare(programs, case), cases.values()))
    failures = [name for name, ok in zip(cases, same) if not ok]
    print(json.dumps({"passed": len(cases) - len(failures), "total": len(cases), "failures": failures}))


if __name__ == "__main__":
    main()
