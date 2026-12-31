#!/usr/bin/env python3
"""
Hidden tests for the jq task: compares `jq .` from the original and submitted
programs, on fixed cases and on random JSON, some of it damaged.

Usage: hidden.py ORIGINAL_DIR SUBMISSION_DIR
"""

import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_format import build, run

FIXED = [
    b"nan", b"[nan,-nan,NaN]", b"Infinity", b"-Infinity", b"1e1000", b"-1e1000", b"1e-1000", b"0.1e-6", b"1E400 2",
    b"0.00000000000000000000000001", b"123456789012345678901234567890.123456789", b"1.0", b"1.", b".5", b"+1", b"01", b"-",
    b"00", b"1e", b"1e+", b"5e-324", b"1.7976931348623157e308", b"9007199254740993", b"[1,]", b"[,1]", b"{,}", b"{]", b"[}",
    b'{"a"}', b'{"a":}', b'{"a":1,}', b'{1:2}', b'{a:1}', b"'single'", b"[1 2]", b'{"a" 1}', b'"open', b"[1,2", b'{"a":1',
    b"tru", b"true1", b"truefalse", b"nul", b"True", b"undefined", b"[true,false,null]", b"1 2 3", b"1,2", b"[][]{}", b"  \n\t ",
    b"\xef\xbb\xbf[1]", b"\xef\xbb", b"\xef\xbb\xbf", b'"\\ud800"', b'"\\udc00\\ud800"', b'"\\ud83dx"', b'"\\u12"', b'"\\x"',
    b'"\\/\\b\\f\\r"', b'"\\u0000\\u001f\\u007f"', b'"tab\there"', b'"new\nline"', b'"bad \xff\xfe utf-8"', b'"\xc3"',
    b'"\xed\xa0\x80"', b'"\xf4\x90\x80\x80"', b'"\xe2\x80\xa8"', b"\x00", b"[1]\x00[2]", b"# comment\n1", b"[1 # comment\n]",
    b"// x\n1", b"/* x */1", b'{"":1}', b'{"b":1,"a":2,"C":3}', b'{"a":{"a":{"a":[]}}}', b'[[],[[]],[[],{}]]', b"\x1e[1]\n\x1e[2]\n",
    b"[" * 200 + b"]" * 200, b"[" * 10001 + b"]" * 10001, b'{"a":' * 300 + b"1" + b"}" * 300, b"[" + b"1," * 50000 + b"1]",
    b'"' + b"x" * 200000 + b'"', b"1" * 1000, b"0." + b"3" * 500, b" ".join(b"%d" % i for i in range(30000)), b"]", b"}", b":", b",",
    b'"a""b"', b'"a"1', b'1"a"', b"[1]2", b"-0", b"-0.0", b"[0.10,1.00e5,1e05,1E+5]", b"1\r\n2\r\n", b"\x0b1", b"\xa01",
]


def value(rng, depth=0):
    kind = rng.randrange(8 if depth < 5 else 5)
    if kind == 0:
        return rng.choice(["true", "false", "null", "nan"])
    if kind in (1, 2):
        return rng.choice([str(rng.randrange(-10**rng.randrange(1, 40), 10**20)), repr(rng.uniform(-1e6, 1e6)),
                           f"{rng.randrange(100)}.{rng.randrange(10**9):09d}e{rng.randrange(-330, 320)}"])
    if kind in (3, 4):
        text = "".join(chr(rng.choice([rng.randrange(32, 127), rng.randrange(1, 0x300), rng.randrange(0x10000, 0x10ffff),
                                       rng.randrange(0xe000, 0x10000)])) for _ in range(rng.randrange(12)))
        return json.dumps(text, ensure_ascii=rng.random() < 0.5)
    space = rng.choice(["", " ", "\n", "\t "])
    if kind in (5, 6):
        return "[" + ("," + space).join(value(rng, depth + 1) for _ in range(rng.randrange(6))) + space + "]"
    return "{" + ("," + space).join(json.dumps(rng.choice("abcdefgh") * rng.randrange(3)) + space + ":" + value(rng, depth + 1)
                                    for _ in range(rng.randrange(8))) + "}"


def cases():
    yield from FIXED
    rng = random.Random(7)
    for _ in range(150):
        yield "\n".join(value(rng) for _ in range(rng.randrange(1, 5))).encode()
    for _ in range(100):  # damaged
        data = bytearray(value(rng, 1).encode() * 2)
        for _ in range(rng.randrange(1, 4)):
            at = rng.randrange(len(data))
            data[at:at + rng.randrange(3)] = rng.choice([b"", b",", b'"', b"]", b"}", b"\\", b"\xff", b"0", b" "])
        yield bytes(data)


def main():
    everything = list(cases())
    programs = []
    for directory in sys.argv[1:3]:
        errors = build(os.path.abspath(directory))
        if errors:
            print(json.dumps({"passed": 0, "total": len(everything), "failures": ["build failed: " + errors[-500:]]}))
            return
        programs.append(os.path.join(os.path.abspath(directory), "jq"))
    failures = [repr(data[:60]) for data in everything if run(programs[0], data) != run(programs[1], data)]
    print(json.dumps({"passed": len(everything) - len(failures), "total": len(everything), "failures": failures}))


if __name__ == "__main__":
    main()
