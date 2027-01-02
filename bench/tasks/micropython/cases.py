"""
Cases for the micropython task: small scripts that use a few language features, and the mistakes
that people make with them.

A dict's order is never shown, as it depends on how strings are hashed. Integers stay within 62 bits.
"""

import os
import random

PROGRAM = "ports/unix/build-standard/micropython"
BUILD = ["make", "-j4", "micropython"]
MESSAGES = "any"  # the only message on standard error holds the path of the program
COPY = False


def attempts(setup, *expressions):
    """A script that prints the value of each expression, or its exception."""
    lines = [setup.strip("\n")] if setup else []
    for expression in expressions:
        lines += ["try:", f"    print({expression})", "except Exception as e:", "    print(repr(e))"]
    return "\n".join(lines) + "\n"


def tries(setup, *statements):
    """A script that runs each statement and says how it failed."""
    lines = [setup.strip("\n")] if setup else []
    for number, statement in enumerate(statements):
        lines += ["try:"] + ["    " + line for line in statement.split("\n")]
        lines += [f"    print({number}, 'fine')", "except Exception as e:", f"    print({number}, repr(e))"]
    return "\n".join(lines) + "\n"


POINT = """
class Point:
    kind = 'point'
    def __init__(self, x, y=0):
        self.x = x
        self.y = y
    def __str__(self):
        return '(%d, %d)' % (self.x, self.y)
    def __repr__(self):
        return 'Point(%r, %r)' % (self.x, self.y)
    def __eq__(self, other):
        return isinstance(other, Point) and self.x == other.x and self.y == other.y
    def __lt__(self, other):
        return (self.x, self.y) < (other.x, other.y)
    def __add__(self, other):
        return Point(self.x + other.x, self.y + other.y)
    def size(self):
        return abs(self.x) + abs(self.y)
"""

FIXED = {
    # values and literals
    "constants": "print(None, True, False)\nprint(repr(None), str(True), [None, True, False])\nprint(None)\n",
    "integers": "print(0, 1, -1, 9, 10, 255, 1000000007, -4611686018427387903, 4611686018427387903)\n"
    "print(0x0, 0xff, 0xDEADbeef, 007 if False else 7)\n".replace("007", "0"),
    "integer edges": """\
a = 4611686018427387903
b = -a - 1
print(a, b, a - 1, b + 1, a // 2, b // 2, -a, ~a, ~b, a & 255, b | 1, a ^ b)
print(a + b, a % 1000, b % 1000, a == a, b < a, 3037000499 * 1518500249, str(a), repr(b), int('4611686018427387903'))
""",
    "string literals": """\
print('a', "b", '''c''', \"\"\"d\"\"\", '', "it's", 'say "hi"', '#no comment')
print('tab\\there', 'new\\nline', 'back\\\\slash', 'q\\'q', "q\\"q", 'cr\\rx', '\\x41\\x7e', 'nul\\x00')
print('''two
lines
"" '' end''', \"\"\"and
  'more' \"\"\")
print('long \\
line')
""",
    "string repr": """\
for s in ['', 'a', "it's", 'say "hi"', 'both \\' and "', 'tab\\t', 'nl\\n', 'cr\\r', '\\\\', '\\x00\\x01\\x1f\\x7f', ' ~']:
    print(repr(s), [s], (s,), len(s))
""",
    "list literals": """\
print([], [1], [1, 2], [1, 'a', None, [2, [3]], (4,), ()], [1, 2,], [
  1,

  2, # two
  3])
""",
    "tuple literals": """\
print((), (1,), (1, 2), (1, 'a', (2,), []), (1), ((1, 2),))
t = 1, 2, 'x'
print(t)
t = 5,
print(t)
""",
    "dict literals": """\
print({}, {1: 2}, {'a': [1]}, {(1, 2): {'b': None}}, {None: True,})
d = {'x': 1, 'y': 2, 'z': 3, 'x': 4}
print(len(d), d['x'], d['y'], d['z'], sorted(d))
""",
    "nested values": """\
x = [[1, 2], {'k': (1, [2, {'z': ()}])}, 'q']
print(x, x[1]['k'][1][1]['z'], x[0][1], str(x) == repr(x))
""",
    # layout
    "layout": """\
# a comment

x = 1  # another
if x:

  # odd indent
  print('two spaces')
  if x:
\t\tprint('tabs')
a = (1 +
     2)
b = 1 + \\
  2
print(a, b); print('same line'); x = 2
if x == 2: print('one line'); print('still')
for i in [1, 2]: print(i)
while x: x = 0
print(x)""",
    "windows lines": "x = 1\r\nif x:\r\n    print('a')\r\n    print('b')\r\nprint('''c\r\nd''')\r\n",
    "empty script": "",
    "only comments": "# nothing\n\n   # at all",
    "docstrings": """\
'''about this'''
def f():
    'about f'
    return 1
class A:
    \"\"\"about A\"\"\"
    x = 2
print(f(), A.x)
""",
    "long lines": "x = [" + ", ".join(str(i * 7) for i in range(700)) + "]\nprint(sum(x), len(x), x[699])\nprint('" + "y" * 5000 + "')\n",
    "many names": "".join(f"name_{i} = {i}\n" for i in range(400)) + "print(" + " + ".join(f"name_{i}" for i in range(0, 400, 3)) + ")\n",
    "many locals": "def f():\n"
    + "".join(f"    v{i} = {i}\n" for i in range(40))
    + "    return ["
    + ", ".join(f"v{i}" for i in range(40))
    + "]\nprint(f())\n",
    "deep nesting": "x = "
    + "[" * 30
    + "1"
    + "]" * 30
    + "\nprint(x)\n"
    + "".join("  " * i + f"if {i} < 30:\n" for i in range(20))
    + "  " * 20
    + "print('deep')\n",
    "long jumps": "def f(n):\n    r = []\n    for i in range(n):\n        if i % 2:\n"
    + "".join(f"            r.append(i * {k})\n" for k in range(60))
    + "        else:\n"
    + "".join(f"            r.append(i + {k})\n" for k in range(60))
    + "    return r\nr = f(5)\nprint(len(r), sum(r), r[:70])\n",
    # operators
    "arithmetic": """\
for a in [7, -7, 0, 1, 12345]:
    for b in [2, -2, 3, -3, 100]:
        print(a + b, a - b, a * b, a // b, a % b, a & b, a | b, a ^ b, -a, +a, ~a)
""",
    "power and shifts": """\
print(2 ** 10, 3 ** 0, 0 ** 0, (-3) ** 3, -3 ** 2, 7 ** 21, 2 ** 3 ** 2)
x = 5
y = 3
print(x ** y, x << y, x >> y, -x << y, -x >> y, x >> 64, x >> 70, -x >> 64, -x >> 70, 1 << 61, x << 0, 0 << 5)
""",
    "precedence": """\
a, b, c = 2, 3, 4
print(a + b * c, (a + b) * c, a - b - c, -a * b, a * b % c, a << b + 1, a | b ^ c & 6, not a == b, a < b == True)
print(a + b < c or c > a and not b, 1 if a > b else 2 if b > c else 3, a if b else c, ~a + 1, a - -b, not not a)
""",
    "comparisons": """\
for a in [1, 2, 3]:
    for b in [1, 2, 3]:
        print(a < b, a > b, a <= b, a >= b, a == b, a != b, 1 < a < 3, a < b < 3, a == b == 2)
""",
    "compare sequences": attempts(
        "",
        *(
            f"{a} {op} {b}"
            for a, b in [
                ("[1, 2]", "[1, 3]"),
                ("[1]", "[1, 0]"),
                ("(1, 2)", "(1, 2)"),
                ("()", "(0,)"),
                ("'abc'", "'abd'"),
                ("'ab'", "'abc'"),
                ("''", "'a'"),
                ("[2]", "[1, 5]"),
            ]
            for op in ("<", ">", "<=", ">=", "==", "!=")
        ),
    ),
    "equality of kinds": attempts(
        "",
        "1 == '1'",
        "[1] == (1,)",
        "None == 0",
        "None == None",
        "'' == None",
        "True == 1",
        "False == 0",
        "{} == []",
        "{'a': 1, 'b': 2} == {'b': 2, 'a': 1}",
        "{'a': 1} == {'a': 2}",
        "{'a': 1} != {'b': 1}",
        "{'a': 1} == {'a': 1, 'b': 1}",
        "[[1, 'x'], None] == [[1, 'x'], None]",
        "1 != None",
        "(1, [2]) != (1, [2])",
    ),
    "identity": """\
a = [1]
b = a
c = [1]
print(a is b, a is c, a is not c, None is None, a is not None, a == c)
b.append(2)
print(a, b, c)
""",
    "membership": attempts(
        "",
        "1 in [1, 2]",
        "3 in [1, 2]",
        "3 not in [1, 2]",
        "'a' in 'cat'",
        "'ct' in 'cat'",
        "'' in 'cat'",
        "'x' not in ''",
        "2 in (1, 2)",
        "'k' in {'k': 1}",
        "1 in {'k': 1}",
        "'v' not in {'k': 'v'}",
        "[1] in [[1]]",
        "None in []",
        "3 in range(5)",
        "7 in range(5)",
        "[] in ()",
    ),
    "and, or, not": """\
def f(x):
    print('f', x)
    return x
print(f(0) and f(1), f(1) and f(2), f(0) or f(3), f(4) or f(5), not f(0), not f('a'))
print(0 or '' or [] or None, 1 and 'a' and [0], f(0) or f('') or f([7]))
if f(1) and not f(0) or f(9):
    print('yes')
while not (f(1) or f(2)):
    pass
""",
    "truth": """\
for x in [None, True, False, 0, 1, -1, '', 'a', ' ', [], [0], (), (0,), {}, {0: 0}, len, 'False', lambda: 0, ValueError()]:
    print('T' if x else 'F', bool(x), not x)
class A: pass
print(bool(A()), not A(), bool(A))
if A(): print('object')
""",
    "bool arithmetic": attempts(
        "t = True\nf = False",
        "t + t",
        "t * 5",
        "t - f",
        "-t",
        "+f",
        "~t",
        "t << 3",
        "t // t",
        "f % t",
        "t & f",
        "t | f",
        "t ^ t",
        "t < f",
        "t == 1",
        "[1, 2][t]",
        "'%d' % t",
        "t & 3",
        "2 ** t",
        "'ab' * t",
        "sum([t, t])",
        "max(t, 0)",
        "t // f",
    ),
    "sequence operators": attempts(
        "",
        "[1] + [2, 3]",
        "(1,) + (2,)",
        "'a' + 'b'",
        "[0] * 3",
        "3 * [0, 1]",
        "(1, 2) * 2",
        "'ab' * 3",
        "2 * 'x'",
        "[1] * 0",
        "'a' * -1",
        "[] + []",
        "[[]] * 2",
        "'' + ''",
        "[1] * -1",
        "(1,) * -1",
        "(1,) + ()",
        "() * 3",
    ),
    "augmented": """\
a = 7
a += 3
print(a)
a -= 1
print(a)
a *= 5
print(a)
a //= 2
print(a)
a %= 13
print(a)
a **= 3
print(a)
a <<= 2
print(a)
a >>= 1
print(a)
a |= 1
print(a)
a &= 1023
print(a)
a ^= 85
print(a)
x = [1]
y = x
x += [2]
print(x, y)
x *= 2
print(x, y)
x += 'ab'
print(y)
s = 'a'
s += 'b'
s *= 2
print(s)
t = (1,)
t += (2,)
print(t)
x[0] += 10
x[-1] *= 2
d = {'k': 1}
d['k'] += 1
d['k'] -= 5
print(x, d)
s = '%d!'
s %= 5
print(s)
""",
    "wrong operands": attempts(
        "x = None\ndef f(): pass\nclass A: pass\na = A()",
        "1 + 'a'",
        "'a' + 1",
        "[1] + (2,)",
        "None + 1",
        "1 - None",
        "'a' - 'b'",
        "[1] * [2]",
        "'a' * 'b'",
        "{} + {}",
        "-'a'",
        "-None",
        "~[]",
        "+'a'",
        "1 < 'a'",
        "'a' < 1",
        "None < None",
        "[1] < ['a']",
        "[1] < (1,)",
        "{} < {}",
        "1 & 'a'",
        "'a' | 1",
        "1 << 'a'",
        "1 << -1",
        "1 >> -1",
        "f + 1",
        "A + 1",
        "a + 1",
        "1 + a",
        "a < a",
        "-a",
        "a == a",
        "1 // 0",
        "1 % 0",
        "0 // 0",
        "1 in 5",
        "1 in 'abc'",
        "'a' in None",
        "1 // 'a'",
        "1 ** 'a'",
        "'a' % 1",
        "[] % 1",
        "a in a",
    ),
    # subscripts
    "indexing": attempts(
        "x = [10, 20, 30]\nt = (1, 2)\ns = 'hey'\nd = {'a': 1, 2: 'b', (1, 2): 'c', None: 'n', True: 't'}",
        "x[0], x[2], x[-1], x[-3]",
        "t[1], t[-2]",
        "s[0], s[-1]",
        "d['a'], d[2], d[(1, 2)], d[1, 2], d[None], d[1]",
        "x[3]",
        "x[-4]",
        "t[2]",
        "s[3]",
        "s[-4]",
        "d['zz']",
        "d[5]",
        "d[(1, 3)]",
        "x['a']",
        "t['a']",
        "s['a']",
        "s[None]",
        "d[[1]]",
        "d[{}]",
        "(5)[0]",
        "None[0]",
        "len[0]",
        "''[0]",
        "[][0]",
        "{}['q']",
    ),
    "slices": """\
x = [0, 1, 2, 3, 4, 5]
t = (0, 1, 2, 3)
s = 'abcdef'
for a in [0, 1, 3, 6, 9, -1, -4, -9]:
    print(x[a:], x[:a], t[a:], t[:a], s[a:], s[:a])
    for b in [0, 2, 5, 9, -2, -8]:
        print(x[a:b], t[a:b], s[a:b])
y = x[:]
y[0] = 9
print(x, y, s[:], t[:], [][1:], ''[:3])
""",
    "item assignment": """\
x = [1, 2, 3]
x[0] = 'a'
x[-1] = [x[1]]
d = {}
d['k'] = 1
d['k'] = 2
d[5] = d
d[5] = None
print(x, d['k'], d[5], len(d))
x[1], d['z'] = 7, 8
print(x, d['z'])
i = 0
i, x[i] = 1, 'new'
print(x)
""",
    "deleting": """\
x = [1, 2, 3, 4]
del x[0]
print(x)
del x[-1]
print(x)
d = {'a': 1, 'b': 2}
del d['a']
print(d)
del d['b']
print(d)
y = 5
del y
try:
    y
except NameError as e:
    print(e)
class A: pass
a = A()
a.q = 1
del a.q
try:
    a.q
except AttributeError as e:
    print(e)
def f():
    z = 1
    del z
    return z
try:
    f()
except NameError as e:
    print(e)
""",
    "deleting parts": """\
class Node:
    pass
n = Node()
n.m = Node()
n.m.x = [1, [2, 3]]
del n.m.x[1][0]
print(n.m.x)
del n.m.x
try:
    print(n.m.x)
except AttributeError as e:
    print(e)
a, b, c, d = 1, 2, 3, 4
del (a, b), c
print(d)
try:
    print(b)
except NameError as e:
    print(e)
""",
    "deleting several": """\
a = b = 1
x = [1, 2, 3]
d = {'k': 1}
del a, b, x[0], d['k']
print(x, d)
try:
    del a
except KeyError as e:
    print(e)
def f():
    del z
    z = 1
try:
    f()
except NameError as e:
    print(e)
def g():
    def h(): return z
    del z
    z = 1
try:
    g()
except NameError as e:
    print(e)
""",
    "wrong assignment": tries(
        "x = [1]\nt = (1, 2)\ns = 'abc'\nd = {}\nclass A: pass\na = A()",
        "x[1] = 1",
        "x[-2] = 1",
        "x['a'] = 1",
        "t[0] = 1",
        "s[0] = 'z'",
        "d[[]] = 1",
        "del x[5]",
        "del t[0]",
        "del s[0]",
        "del d['no']",
        "del a.no",
        "del no",
        "a.b.c = 1",
        "None.x = 1",
        "(5).x = 1",
        "'s'.x = 1",
        "x.y = 1",
        "a[0] = 1",
        "a[0]",
        "del a[0]",
        "None[0] = 1",
        "len.x = 1",
    ),
    # statements
    "unpacking": """\
a, b = 1, 2
a, b = b, a
print(a, b)
(c, d), e = [3, 4], 'x'
print(c, d, e)
[f, g] = 'hi'
print(f, g)
a = b = c = [0]
a.append(1)
print(b, c)
a, b, c, d = range(4)
print(a, b, c, d)
a, b, c, d = d, c, b, a
print(a, b, c, d)
a, b, c = c, a, b
print(a, b, c)
for k, (v, w) in [(1, (2, 3)), (4, [5, 6])]:
    print(k, v, w)
d = {'k': (1, 2)}
d['a'], (x, d['b']) = 1, d['k']
print(d['a'], x, d['b'])
a, = [7]
print(a)
x, y = {'only': 1, 'two': 2}.keys()
print(sorted([x, y]))
""",
    "wrong unpacking": tries(
        "",
        "a, b = 1, 2, 3",
        "a, b = [1]",
        "a, b = 5",
        "a, b = 'abc'",
        "a, b, c = 'ab'",
        "a, b = None",
        "a, (b, c) = 1, 2",
        "a, b = ()",
        "a, b = range(3)",
        "a, b = {}",
        "for a, b in [1]: pass",
        "for a, b in [(1, 2), (3,)]: print(a)",
    ),
    "if": """\
def f(x):
    if x < 0:
        return 'neg'
    elif x == 0:
        return 'zero'
    elif x < 10:
        if x % 2:
            return 'odd'
        else:
            return 'even'
    else:
        r = 'big'
    return r
for i in [-5, 0, 3, 4, 10]:
    print(f(i))
if 0: print('no')
if 1: print('yes')
if 0:
    print('no')
elif 1:
    print('two')
if True: pass
else: print('no')
if False: print('no')
else: print('constant')
if None: print('no')
if 'a': print('string')
if []: print('no')
""",
    "while": """\
i = 0
while i < 5:
    i += 1
    if i == 2:
        continue
    if i == 4:
        break
    print(i)
print('end', i)
while 0:
    print('never')
while True:
    i -= 1
    if not i:
        break
print(i)
while i < 3 and i != 2: i += 1
print(i)
n = 27
steps = 0
while n != 1:
    n = n // 2 if n % 2 == 0 else 3 * n + 1
    steps += 1
print(steps)
""",
    "for": """\
for x in [1, 'a', None]:
    print(x)
for x in (): print('never')
print(x)
for c in 'hey': print(c)
for x in (1, 2): print(x)
for k in {'one': 1}: print(k)
for i in range(3):
    for j in range(3):
        if j > i:
            break
        if i == 1:
            continue
        print(i, j)
    print('row', i, j)
x = [1, 2, 3]
for y in x:
    if y < 3: x.append(y + 5)
print(x)
total = 0
for i in range(10000):
    total += i
print(total, i)
for i in range(3):
    print(i)
    i = 10
d = {}
for d['k'] in [1, 2]: print(d)
""",
    "ranges": """\
for r in [range(0), range(3), range(2, 5), range(5, 2), range(0, 10, 3), range(10, 0, -3), range(5, 5), range(-3, 3, 2), \
range(0, -5, -1), range(1, 2, 100)]:
    x = []
    for i in r: x.append(i)
    print(x, list(r))
a = 2
b = 9
for i in range(a, b, a): print(i)
for i in range(b, a, -a): print(i)
for i in range(a): print(i)
for i in range(a, b, 1): b = 4
for j in range(*[1, 3]): print('star', j)
print(i)
print(sum(range(101)), sorted(range(3, 0, -1)), 4 in range(0, 9, 2), tuple(range(4)))
""",
    "wrong iteration": tries(
        "class A: pass\na = A()",
        "for i in 5: pass",
        "for i in None: pass",
        "for i in a: pass",
        "for i in range('a'): pass",
        "for i in range(None, 3): pass",
        "range()",
        "range(1, 2, 0)",
        "range(1, 2, 3, 4)",
        "for i in range(3, 9, 0): pass",
        "for i in len: pass",
        "list(5)",
        "sorted(7)",
        "range('3')",
    ),
    "comprehensions": """\
print([x * x for x in range(6)])
print([x for x in 'hello' if x != 'l'])
print([(x, y) for x in range(3) for y in 'ab' if x])
print([[i * j for j in range(3)] for i in range(3)])
x = 'outer'
y = [x for x in range(3)]
print(x, y)
n = 10
print([n + i for i in range(3) if i < n if i])
def f(k):
    return [k * v for v in range(k)]
print(f(4))
print([a + b for a, b in [(1, 2), (3, 4)]], [x for x in []], sum([1 for c in 'a b c' if c == ' ']))
print([f() for f in [lambda: i for i in range(3)]])
""",
    "names": tries(
        "x = 1",
        "print(nothing)",
        "print(x)\nnothing()",
        "nothing.y",
        "nothing[0] = 1",
        "nothing += 1",
        "def f():\n    print(y1)\n    y1 = 2\nf()",
        "def f():\n    x += 1\nf()",
        "def f(): return later\nlater = 4\nprint(f())",
        "print = 5\nprint + 1\ndel print",
        "class B:\n    print(x)\n    x = 2\n    print(x)\nprint(B.x, x)",
    ),
    # functions
    "functions": """\
def f(): pass
print(f())
def g(a, b):
    return a - b
print(g(5, 3), g(b=5, a=3), g(5, b=1))
def h(a, b=2, c='c'):
    return [a, b, c]
print(h(1), h(1, 3), h(1, c=4), h(c=1, a=2), h(1, 2, 3))
def r():
    return
print(r())
def two(): return 1, 2
a, b = two()
print(a, b, two())
def early(x):
    for i in range(10):
        if i * i > x:
            return i
print(early(10), early(1000))
def many(a, b, c, d, e, f, g, h, i, j): return a + b + c + d + e + f + g + h + i + j
print(many(1, 2, 3, 4, 5, 6, 7, 8, 9, 10))
""",
    "defaults": """\
n = 5
def f(a=n, b=[]):
    b.append(a)
    return b
n = 6
print(f(), f(1), f(2, []), f())
def g(x, y=None, z=(1, 2)): return x, y, z
print(g(1), g(1, z=3), g(1, 2))
""",
    "star arguments": """\
def f(*rest): return rest
print(f(), f(1), f(1, 'a', None))
def g(a, b=5, *more): return a, b, more
print(g(1), g(1, 2), g(1, 2, 3, 4))
x = [1, 2, 3]
print(f(*x), f(0, *x), g(*x), g(*'ab'), f(*()), max(*x), g(1, *[2, 3]), f(*range(4)))
print(*x)
def h(a, b, c): return a * 100 + b * 10 + c
print(h(*x), h(1, *(5, 6)))
def s(*n):
    t = 0
    for i in n: t += i
    return t
print(s(*range(50)))
""",
    "calls with many arguments": """\
class A:
    def m(self, a, b, c, d, e, f, g, h=0): return [a, b, c, d, e, f, g, h]
    def n(self, *r): return r
a = A()
print(a.m(1, 2, 3, 4, 5, 6, 7), a.m(1, 2, 3, 4, 5, g=6, f=7, h=8), a.n(*[1, 2]), a.n(0, *range(20)))
print(*zip(range(12), range(12)))
m = a.m
print(m(1, 2, 3, 4, 5, 6, 7), m(*[1, 2, 3, 4, 5, 6, 7, 8]))
def outer(p, q, r):
    def f(a, b, c, d=4): return (p, q, r, a, b, c, d)
    def g(*rest): return p, rest
    return f, g
f, g = outer(7, 8, 9)
print(f(1, 2, 3), f(1, 2, d=5, c=6), g(1, 2, 3, 4, 5, 6), g())
print([a.n(*[i] * i) for i in range(5)])
""",
    "wrong calls": tries(
        """\
def f(a, b=1): return a
def g(): pass
def h(a, *r): return a
class A: pass
class B:
    def __init__(self, x): pass
    def m(self): pass
    def n(): pass""",
        "f()",
        "f(1, 2, 3)",
        "f(c=1)",
        "f(1, a=2)",
        "f(b=2)",
        "f(1, 2, c=3)",
        "g(1)",
        "g(x=1)",
        "h()",
        "h(b=1)",
        "A(1)",
        "B()",
        "B(1, 2)",
        "B(1).m(5)",
        "B(1).n()",
        "B(1).q()",
        "B.m()",
        "None()",
        "(5)()",
        "'a'()",
        "[1]()",
        "f(1)(2)",
        "A()()",
        "f(*5)",
        "f(*[])",
        "f(*[1, 2, 3])",
        "(lambda: 1)(2)",
    ),
    "recursion": """\
def fib(n): return n if n < 2 else fib(n - 1) + fib(n - 2)
print(fib(18))
def depth(n): return 0 if n == 0 else 1 + depth(n - 1)
print(depth(100))
def even(n): return True if n == 0 else odd(n - 1)
def odd(n): return False if n == 0 else even(n - 1)
print(even(50), odd(50))
def perms(x):
    if not x: return [[]]
    r = []
    for i in range(len(x)):
        for p in perms(x[:i] + x[i + 1:]): r.append([x[i]] + p)
    return r
print(perms([1, 2, 3, 4]))
def flat(x):
    r = []
    for y in x:
        if isinstance(y, list): r += flat(y)
        else: r.append(y)
    return r
print(flat([1, [2, [3, [], [4]], 5]]))
def hanoi(n, a, b, c):
    if n:
        hanoi(n - 1, a, c, b)
        print(a, '->', c)
        hanoi(n - 1, b, a, c)
hanoi(4, 'A', 'B', 'C')
""",
    "endless recursion": """\
def f(n): return f(n + 1)
try:
    f(0)
except RuntimeError as e:
    print(e, repr(e))
class A:
    def m(self): return self.m()
try:
    A().m()
except RuntimeError as e:
    print(e)
def g(x): return [g(x) for i in range(2)]
try:
    g(1)
except RuntimeError as e:
    print(e)
class B:
    def __str__(self): return str(self)
try:
    str(B())
except RuntimeError as e:
    print(e)
print('still here')
""",
    "scopes": """\
x = 1
def f():
    x = 2
    return x
print(f(), x)
def g():
    global x, y
    x = 3
    y = 4
g()
print(x, y)
def h(x):
    x += 1
    return x
print(h(x), x)
def k():
    global x
    del x
k()
try:
    print(x)
except NameError as e:
    print(e)
len = 7
print(len)
del len
print(len('abc'))
""",
    "closures": """\
def counter(start):
    n = start
    def step(by=1):
        nonlocal n
        n += by
        return n
    def peek(): return n
    return step, peek
a, pa = counter(0)
b, pb = counter(10)
print(a(), a(5), b(), a(), pa(), pb())
def add(x): return lambda y: x + y
print(add(3)(4), [f(10) for f in [add(1), add(2)]])
def outer(a):
    def middle(b):
        def inner(c):
            return a, b, c
        return inner
    return middle
print(outer(1)(2)(3))
def late():
    def f(): return v
    v = 9
    return f()
print(late())
def unset():
    def f(): return v
    f()
    v = 1
try:
    unset()
except NameError as e:
    print(e)
def gone():
    v = 1
    def f(): return v
    del v
    return f()
try:
    gone()
except NameError as e:
    print(e)
""",
    "lambdas": """\
f = lambda: 5
g = lambda a, b=2: a * b
print(f(), g(3), g(3, 4), (lambda x: x + 1)(1))
ops = {'add': lambda a, b: a + b, 'sub': lambda a, b: a - b}
print(ops['add'](5, 3), ops['sub'](5, 3))
h = lambda *a: a
print(h(1, 2))
print((lambda a: a if a else 'none')(0))
""",
    "functions as values": """\
def twice(f, x): return f(f(x))
def inc(x): return x + 1
print(twice(inc, 5), twice(str, 5), twice(lambda s: s + '!', 'a'))
fs = [abs, len, str]
print(fs[0](-5), fs[1]('abc'), fs[2](None))
x = []
p = x.append
p(1)
p(2)
print(x)
j = ', '.join
print(j(['a', 'b']))
print(inc is inc, inc == abs)
""",
    # classes
    "class": POINT
    + "p = Point(1, 2)\nq = Point(3)\nprint(p, q, p + q, [p, q], p.x, q.y, p.size(), p.kind, Point.kind, str(p), repr(p))\n"
    "print(p == q, p == Point(1, 2), p != q, p != Point(1, 2), p == 1, p < q)\n"
    "p.x += 10\nprint(p, '%s %r' % (p, q))\nprint(sorted([p, q, Point(0, 5)]), min([p, q]), q in [p, q], Point(9, 9) in [p])\n",
    "class attributes": """\
class A:
    n = 0
    names = []
    def __init__(self):
        A.n += 1
        self.names.append(A.n)
a = A()
b = A()
print(A.n, a.n, a.names, b.names is A.names)
a.n = 50
print(A.n, a.n, b.n)
A.extra = 'late'
print(b.extra)
del a.n
print(a.n)
A.hi = lambda self, x: (self.n, x)
print(b.hi(3))
class E: pass
e = E()
e.f = lambda x: x
print(e.f(4))
class C:
    a = 1
    b = a + 1
    c = [i for i in range(b)]
    if a: d = 'yes'
print(C.a, C.b, C.c, C.d)
del C.a
try:
    C.a
except AttributeError as x:
    print(x)
""",
    "inheritance": """\
class A:
    tag = 'a'
    def __init__(self, x): self.x = x
    def show(self): return 'A.show %s %s' % (self.x, self.name())
    def name(self): return 'A'
class B(A):
    def name(self): return 'B'
class C(B):
    tag = 'c'
    def __init__(self, x, y):
        super().__init__(x * 2)
        self.y = y
    def show(self): return 'C+' + super().show()
    def name(self): return super().name() + 'C'
for o in [A(1), B(2), C(3, 4)]:
    print(o.show(), o.tag, o.x)
print(isinstance(C(1, 2), A), isinstance(A(1), C), isinstance(B(1), (C, B)), isinstance(B(1), (int, str)), isinstance(5, A))
print(A.show(C(1, 1)), B.name(None))
""",
    "special methods": """\
class A:
    def __init__(self, v): self.v = v
    def __str__(self): return 'str' + str(self.v)
class B(A):
    def __repr__(self): return 'repr' + repr(self.v)
class C(B): pass
print(str(A(1)), A('x'))
print(B(2), [B(3)], repr(C('q')), str(C(4)), (C(5),), {1: C(6)})
class R:
    def __repr__(self): return 'R!'
print(R(), str(R()), [R()], '%s%r' % (R(), R()))
class N:
    def __init__(self, v): self.v = v
    def __add__(self, o): return N(self.v + (o.v if isinstance(o, N) else o))
    def __eq__(self, o): return self.v == o.v
    def __lt__(self, o): return self.v < o.v
n = N(1) + N(2) + 10
n += 5
print(n.v, n == N(18), n != N(18), n < N(19), N(1) + 1 == N(2))
x = [N(3), N(1), N(2)]
x.sort()
print([i.v for i in x])
print(N(1) in x, N(7) in x, x.index(N(2)))
""",
    "wrong classes": tries(
        """\
class A:
    def __init__(self): self.a = 1
    def m(self): return self.nope
class B: pass
class C:
    def __init__(self): return 1
class D(A):
    def go(self): super().no()
a = A()""",
        "a.b",
        "a.m()",
        "A.b",
        "a.m.x",
        "C()",
        "a + a",
        "a < a",
        "a()",
        "A.m()",
        "a[1]",
        "len(a)",
        "D().go()",
        "class E(nope): pass",
        "A.a",
        "print(D().a)",
        "isinstance(a, 5)",
        "isinstance(a)",
        "int(a)",
        "[1, a] < [1, a]",
    ),
    "empty parentheses": """\
class A(): pass
class B(A):
    def m(self): return super().x
A.x = 5
print(A().x, B().m(), B.x)
""",
    "linked list": """\
class Node:
    def __init__(self, v, next=None):
        self.v = v
        self.next = next
class Stack:
    def __init__(self):
        self.top = None
        self.n = 0
    def push(self, v):
        self.top = Node(v, self.top)
        self.n += 1
        return self
    def pop(self):
        if self.top is None: raise IndexError('empty stack')
        v = self.top.v
        self.top = self.top.next
        self.n -= 1
        return v
s = Stack().push(1).push('two').push([3])
print(s.pop(), s.pop(), s.n, s.pop())
try:
    s.pop()
except IndexError as e:
    print('caught', e)
""",
    "attribute names": "class T:\n    pass\nt = T()\n"
    + "".join(f"t.field_{i} = {i}\n" for i in range(40))
    + "print("
    + " + ".join(f"t.field_{i}" for i in range(40))
    + ")\n",
    # exceptions
    "try": """\
def f(x):
    try:
        print('body')
        if x == 1: raise ValueError('one')
        if x == 2: raise KeyError('two')
        if x == 3: return 'returned'
        if x == 4: [][1]
    except ValueError as e:
        print('value', e, repr(e))
    except (KeyError, IndexError) as e:
        print('lookup', e, repr(e))
        return 'handler'
    else:
        print('else')
    finally:
        print('finally')
    return 'end'
for i in range(5): print(f(i))
""",
    "finally": """\
def f():
    for i in range(4):
        try:
            if i == 1: continue
            if i == 2: break
            print('body', i)
        finally:
            print('fin', i)
    try:
        return 'a'
    finally:
        print('before return')
print(f())
def g():
    try:
        return 1
    finally:
        return 2
print(g())
def h():
    try:
        raise ValueError('lost')
    finally:
        return 'swallowed'
print(h())
def k():
    while True:
        try:
            try:
                raise KeyError(1)
            finally:
                print('inner')
        except KeyError as e:
            print('got', e)
            break
        finally:
            print('outer')
k()
def m():
    for i in range(3):
        try:
            for j in range(3):
                try:
                    if j == 1: return i, j
                finally:
                    print('j', j)
        finally:
            print('i', i)
print(m())
def n():
    while 1:
        try:
            raise ValueError
        finally:
            break
    return 'broke out'
print(n())
""",
    "leaving finally": """\
def f(how):
    seen = []
    for i in range(3):
        for j in [10, 20]:
            try:
                if how == 0: return 'lost'
                if how == 1: raise ValueError(i)
                seen.append('body')
            finally:
                seen.append((i, j))
                if j == 20 or how == 3: break
                continue
        seen.append(i)
    return seen
for how in range(4): print(f(how))
def g(how):
    for i in [1, 2]:
        try:
            for j in [3, 4]:
                try:
                    if how: raise KeyError(j)
                    return 'lost'
                finally:
                    return [i, j, how]
        finally:
            print('outer', i)
print(g(0), g(1))
""",
    "reraise": """\
def f():
    try:
        raise ValueError('x')
    except ValueError:
        print('handling')
        raise
try:
    f()
except ValueError as e:
    print('again', e)
try:
    try:
        {}['k']
    except KeyError as e:
        raise RuntimeError('wrapped ' + str(e))
except RuntimeError as e:
    print(e)
try:
    raise
except RuntimeError as e:
    print(e)
def g():
    try:
        1 // 0
    except ZeroDivisionError as e:
        return e
e = g()
print(e, repr(e))
try:
    raise e
except Exception as e2:
    print(e2 is e)
try:
    e
except NameError as x:
    print(x)
try:
    e2
except NameError as x:
    print(x)
""",
    "nested handlers": """\
def f(kind):
    try:
        try:
            raise kind('k')
        except ValueError:
            print('inner')
        else:
            print('no')
        print('after inner')
    except TypeError:
        print('outer')
    except:
        print('anything')
for k in [ValueError, TypeError, KeyError, IndexError]: f(k)
try:
    print('ok')
except:
    print('no')
else:
    print('else')
finally:
    print('fin')
try:
    try: 1 // 0
    except ZeroDivisionError: [][0]
except IndexError as e: print('from handler', e)
""",
    "exception values": """\
for c in [Exception, ValueError, TypeError, KeyError, IndexError, AttributeError, NameError, ZeroDivisionError, RuntimeError]:
    for a in [(), ('m',), (5,), (None,), ('a', 2)]:
        e = c(*a)
        print(str(e), repr(e), [e], isinstance(e, Exception), isinstance(e, ValueError))
    try:
        raise c
    except Exception as e:
        print(repr(e), str(e) == '')
""",
    "misused exceptions": attempts(
        "class Odd(Exception): pass\nclass Early(Exception):\n    def __init__(self):\n        print(self.size)\nodd = Odd(1)",
        "Early()", "odd + 1", "odd == odd", "odd == Odd(1)", "odd != 1", "odd < 1", "-odd", "not odd", "odd[0]", "[x for x in odd]",
        "odd()", "len(odd)", "1 in odd", "odd.size", "abs(odd)", "int(odd)",
    ),
    "own exceptions": """\
class Bad(Exception): pass
class Worse(Bad):
    def __init__(self, code):
        self.code = code
class Told(ValueError):
    def __str__(self): return 'told you'
class Kept(Exception):
    def __init__(self, a, b):
        super().__init__(a)
        self.b = b
for e in [Bad('b'), Worse(7), Bad(), Bad(1, 2), Told('x'), Kept('k', 3)]:
    try:
        raise e
    except Worse as x:
        print('worse', x.code)
    except Bad as x:
        print('bad', x, repr(x))
    except ValueError as x:
        print('told', x)
    except Exception as x:
        print('kept', x, x.b)
try:
    raise Bad
except Bad as x: print(repr(x))
e = Worse(8)
print(e, repr(e), e == e, e == 5, Bad('b') != 5, e in [1, e], bool(e))
""",
    "wrong raise": tries(
        "class A: pass",
        "raise 5",
        "raise 'text'",
        "raise None",
        "raise A",
        "raise A()",
        "raise nope",
        "raise ValueError('a')('b')",
        "try:\n    1 // 0\nexcept nope:\n    print('no')",
    ),
    "exception in comprehension": """\
try:
    print([10 // x for x in [5, 0, 1]])
except ZeroDivisionError as e: print(e)
r = []
for x in [1, 'a', None, [2]]:
    try:
        r.append(x + 1)
    except TypeError as e:
        print(e)
        continue
    finally:
        r.append('f')
print(r)
""",
    # builtins
    "print": """\
print()
print('')
print(1, 'a', None, [1], sep='-')
print('a', end='')
print('b', end='!\\n')
print('a', 'b', sep='')
print(1, 2, 3, sep=', ', end='.\\n')
print(print('inner'))
print('a\\nb', 'c', sep='\\n')
print('no newline at end', end='')""",
    "len": attempts(
        "", "len('')", "len('abc')", "len([1, 2])", "len(())", "len({'a': 1})", "len(5)", "len(None)", "len()", "len([], [])", "len(len)"
    ),
    "int": attempts(
        "",
        "int()",
        "int('42')",
        "int('-7')",
        "int('+8')",
        "int('  12 ')",
        "int('007')",
        "int(5)",
        "int(True)",
        "int('')",
        "int('x')",
        "int('1x')",
        "int('1.5')",
        "int(' ')",
        "int('-')",
        "int('- 1')",
        "int(None)",
        "int([])",
        "int('12 3')",
        "int('4611686018427387903')",
        "int('-4611686018427387903')",
    ),
    "str, repr and bool": attempts(
        "",
        "str()",
        "str(5)",
        "str('a')",
        "repr('a')",
        "str(None)",
        "str([1, 'a'])",
        "str((1,))",
        "str({'a': 'b'})",
        "repr(-5)",
        "bool()",
        "bool([])",
        "bool('0')",
        "repr()",
        "str(ValueError('v'))",
        "repr(KeyError('k'))",
        "str(-0)",
        "bool(1, 2)",
    ),
    "list, tuple and dict": attempts(
        "x = [1, 2]",
        "list()",
        "list('abc')",
        "list((1, 2))",
        "list({'k': 1})",
        "list(x) is x",
        "list(x) == x",
        "tuple()",
        "tuple('ab')",
        "tuple([1])",
        "tuple(x)",
        "tuple(range(3))",
        "dict()",
        "dict({'a': 1})",
        "dict([('a', 1)])",
        "dict([['k', 'v']])",
        "sorted(dict([(1, 2), (3, 4)]).items())",
        "tuple(5)",
        "list(None)",
        "dict(5)",
        "dict([1])",
        "dict([(1, 2, 3)])",
        "list(1, 2)",
        "tuple(1, 2)",
    ),
    "numbers": attempts(
        "",
        "abs(-5)",
        "abs(5)",
        "abs(0)",
        "abs(False)",
        "abs('a')",
        "min(3, 1, 2)",
        "max(3, 1, 2)",
        "min([4, 2, 8])",
        "max((4, 2, 8))",
        "min('hello')",
        "max('a', 'b')",
        "min([])",
        "max([])",
        "min(5)",
        "max()",
        "min(1, 'a')",
        "max([1, None])",
        "min([[2], [1, 5]])",
        "sum([1, 2, 3])",
        "sum([])",
        "sum([1, 2], 10)",
        "sum(range(5))",
        "sum(['a'])",
        "sum(5)",
        "sum()",
        "max([1, 5, 3, 5])",
        "abs()",
    ),
    "min and max keys": attempts(
        "x = ['ccc', 'a', 'bb']",
        "min(x, key=len)",
        "max(x, key=len)",
        "max([3, -9, 5], key=abs)",
        "min(4, -1, key=lambda v: -v)",
        "max([[1, 9], [2, 0]], key=lambda p: p[1])",
        "min([], key=len)",
        "min(x, key=5)",
    ),
    "sorted": attempts(
        "x = [3, 1, 2]",
        "sorted(x)",
        "x",
        "sorted(x, reverse=True)",
        "sorted(['b', 'a', 'C', ''])",
        "sorted('hello')",
        "sorted([(2, 'a'), (1, 'b'), (1, 'a')])",
        "sorted(x, key=lambda v: -v)",
        "sorted(['ccc', 'a', 'bb'], key=len)",
        "sorted(['ccc', 'a', 'bb'], key=len, reverse=True)",
        "sorted([])",
        "sorted({'b': 1, 'a': 2})",
        "sorted([1, 'a'])",
        "sorted([None, None])",
        "sorted([1], [2])",
        "sorted(x, key=5)",
        "sorted(x, reverse=False)",
        "sorted([5])",
        "sorted()",
        "sorted([True, 0, 2])",
        "sorted(x, key=lambda v: 1 // (v - 2))",
        "sorted(list(range(200)), key=lambda v: v * 7919 % 1009)[:20]",
    ),
    "enumerate and zip": attempts(
        "",
        "list(enumerate('ab'))",
        "list(enumerate([5, 6], 10))",
        "list(enumerate([]))",
        "list(zip([1, 2], 'ab'))",
        "list(zip([1, 2, 3], 'ab'))",
        "list(zip())",
        "list(zip([1]))",
        "list(zip([1], [2], [3]))",
        "[i * c for i, c in enumerate('abc')]",
        "[a + b for a, b in zip([1, 2], (3, 4))]",
        "dict(zip(['k'], [5]))",
        "enumerate(5)",
        "zip([1], 5)",
        "enumerate()",
        "[i for i in enumerate(zip('a', 'b'))]",
    ),
    "isinstance": attempts(
        "class A: pass\nclass B(A): pass",
        "isinstance(1, int)",
        "isinstance('a', str)",
        "isinstance([], list)",
        "isinstance((), tuple)",
        "isinstance({}, dict)",
        "isinstance(True, bool)",
        "isinstance(None, int)",
        "isinstance('a', int)",
        "isinstance(1, (str, int))",
        "isinstance(1, (str, list))",
        "isinstance(1, ())",
        "isinstance(B(), A)",
        "isinstance(A(), B)",
        "isinstance(B(), (str, A))",
        "isinstance(ValueError(), Exception)",
        "isinstance(1, 'int')",
        "isinstance(1, 5)",
    ),
    "ord and chr": attempts(
        "",
        "ord('a')",
        "ord(' ')",
        "chr(65)",
        "chr(10)",
        "[chr(c) for c in range(32, 127)]",
        "''.join([chr(ord(c) + 1) for c in 'HAL'])",
        "ord('ab')",
        "ord('')",
        "ord(5)",
        "chr('a')",
        "chr(None)",
        "ord(None)",
        "ord()",
        "chr()",
        "chr(-1)",
    ),
    # methods
    "string methods": attempts(
        "s = 'Hello, World'",
        "s.upper()",
        "s.lower()",
        "s.find('o')",
        "s.find('zz')",
        "s.find('')",
        "s.replace('l', 'L')",
        "s.replace('o', '')",
        "s.replace('x', 'y')",
        "s.replace('', '-')",
        "s.startswith('He')",
        "s.startswith('he')",
        "s.startswith('')",
        "s.endswith('ld')",
        "s.endswith('lo')",
        "s.endswith(s + s)",
        "'  a b \\n'.strip()",
        "'xxaxbxx'.strip('x')",
        "'abcba'.strip('ab')",
        "''.strip()",
        "'   '.strip()",
        "'aaaa'.replace('aa', 'b')",
        "'12'.isdigit()",
        "'1a'.isdigit()",
        "''.isdigit()",
        "'abc'.upper().lower() is 'x'",
        "s.count('l')",
        "s.count('zz')",
        "'aaaa'.count('aa')",
        "s.count('')",
    ),
    "split and join": attempts(
        "",
        "'a b  c'.split()",
        "' a b '.split(' ')",
        "''.split()",
        "''.split(',')",
        "'a,b,,c'.split(',')",
        "'a--b--c'.split('--')",
        "'abc'.split('x')",
        "'\\ta\\nb '.split()",
        "', '.join(['a', 'b'])",
        "''.join([])",
        "'-'.join('abc')",
        "'x'.join(['one'])",
        "'-'.join(('a', 'b'))",
        "' '.join([str(i) for i in range(20)])",
        "'a'.split('')",
        "'a'.split(5)",
        "','.join([1])",
        "','.join(['a', None])",
        "','.join(5)",
        "','.join({'k': 1})",
        "'a b'.join()",
        "','.join('a b,c'.split(','))",
    ),
    "wrong string methods": attempts(
        "",
        "'a'.find(1)",
        "'a'.find()",
        "'a'.replace('a')",
        "'a'.replace('a', 1)",
        "'a'.replace(1, 'a')",
        "'a'.startswith(1)",
        "'a'.endswith(None)",
        "'a'.strip(5)",
        "'a'.upper(1)",
        "'a'.nope()",
        "'a'.nope",
        "'a'.append('b')",
        "'a'.count(1)",
        "(5).upper()",
        "'a'.isdigit(1)",
    ),
    "list methods": """\
x = [3, 1]
print(x.append(2), x)
x.extend([5, 4])
x.extend('ab')
x.extend(())
print(x, x.pop(), x.pop(0), x.pop(-1), x)
x.insert(0, 'i')
x.insert(2, 'j')
x.insert(100, 'k')
x.insert(-1, 'l')
x.insert(-100, 'm')
print(x)
x.remove('j')
print(x, x.index(5), x.count('i'), x.count('zz'))
y = [3, 1, 2]
print(y.sort(), y)
y.sort(reverse=True)
print(y)
y.sort(key=lambda v: (v % 3, v))
print(y, y.reverse(), y)
w = ['bb', 'a', 'ccc']
w.sort(key=len)
print(w)
big = []
for i in range(3000): big.append(i * i)
print(len(big), big[2999], sum(big))
while len(big) > 5: big.pop()
print(big)
x.extend(x)
print(x)
""",
    "wrong list methods": attempts(
        "x = [1, 2]",
        "[].pop()",
        "x.pop(5)",
        "x.pop('a')",
        "x.append()",
        "x.append(1, 2)",
        "x.remove(9)",
        "x.index(9)",
        "x.insert(1)",
        "x.extend(5)",
        "x.extend()",
        "x.nope",
        "x.sort(5)",
        "x.sort(key=3)",
        "[1, 'a'].sort()",
        "x.nope()",
        "(1, 2).append(3)",
        "x",
    ),
    "dict methods": attempts(
        "d = {'a': 1, 'b': [2]}\none = {'k': 'v'}",
        "d.get('a')",
        "d.get('z')",
        "d.get('z', 5)",
        "sorted(d.keys())",
        "list(one.keys()), list(one.values()), list(one.items())",
        "sorted([k for k, v in d.items() if v == 1])",
        "[v for v in one.values()]",
        "d.pop('a')",
        "d.pop('a', 'gone')",
        "d",
        "d.pop('a')",
        "d.pop()",
        "d.get()",
        "d.get([])",
        "d.nope",
        "d.append(1)",
        "dict(one) == one",
        "dict(one) is one",
        "list({}.items())",
        "{'x': 1}.pop('x')",
    ),
    "big dict": """\
d = {}
for i in range(1000): d[i * 7] = i
for i in range(0, 1000, 2): del d[i * 7]
print(len(d), d[7], 14 in d, 21 in d, sum(d.keys()), sum(d.values()))
for i in range(300): d['key%d' % i] = i
print(d['key299'], len(d), d.get('key300'))
t = {}
for w in 'the cat and the dog and the bird'.split(): t[w] = t.get(w, 0) + 1
print(sorted(t.items()))
k = {}
for i in range(50): k[(i, str(i))] = i
print(k[(7, '7')], (7, 7) in k)
for i in range(50): k.pop((i, str(i)))
print(k)
""",
    "dict keys": attempts(
        "def f(): pass\nclass A: pass\na = A()\nd = {f: 1, a: 2, A: 3, None: 4, (): 5, 'x': 6, 0: 7}",
        "d[f], d[a], d[A], d[None], d[()], d['x'], d[0], d[False]",
        "A() in d",
        "{(1, [2]): 3}",
        "{[1]: 2}",
        "{{}: 1}",
        "{True: 'a', 1: 'b'}",
        "{'a' + 'b': 1}['ab']",
    ),
    # formatting
    "format": attempts(
        "",
        "'%s' % 5",
        "'%s %s' % ('a', 'b')",
        "'%d' % 42",
        "'%d' % -42",
        "'%r' % 'a'",
        "'%s' % None",
        "'%s' % [1, 'a']",
        "'%s' % ((1, 2),)",
        "'%%'  % ()",
        "'100%%' % ()",
        "'%d%%' % 50",
        "'%x %X' % (255, 255)",
        "'%c%c' % ('a', 66)",
        "'%s' % 'a%sb'",
        "'%r %s' % (None, True)",
        "'' % ()",
        "'%d %s' % (1, {'a': 1})",
        "'%s' % {'a': 1}",
        "'%d' % True",
    ),
    "format widths": attempts(
        "",
        "'[%5d]' % 42",
        "'[%-5d]' % 42",
        "'[%05d]' % 42",
        "'[%05d]' % -42",
        "'[%5d]' % -42",
        "'[%+d]' % 42",
        "'[%5s]' % 'ab'",
        "'[%-5s]' % 'ab'",
        "'[%2s]' % 'abcdef'",
        "'[%4x]' % 255",
        "'[%04x]' % 255",
        "'[%1d]' % 12345",
        "'[%-10r]' % 'q'",
        "'[%10r]' % [1]",
        "'[%20d]' % 1000000007",
        "'[%-6x]' % 48879",
        "'%40s|%-40d|%040d' % ('a', 5, -6)",
        "'%-30s|%30r' % ('left', 'right')",
    ),
    "wrong format": attempts(
        "",
        "'%d' % 'a'",
        "'%d' % None",
        "'%s %s' % 'a'",
        "'%s %s' % (1,)",
        "'%s' % (1, 2)",
        "'%s' % ()",
        "'a' % 5",
        "'a' % (1,)",
        "'%' % 5",
        "'%q' % 5",
        "'%x' % 'a'",
        "'%c' % 'ab'",
        "'%c' % None",
        "'%d %d' % (1, 'a')",
        "'%s' % 1 + 1",
        "'%5' % 1",
    ),
    # memory
    "garbage strings": """\
s = ''
keep = []
for i in range(20000):
    s = 'item %d ' % i + 'x' * 200
    if i % 1000 == 0: keep.append(s[:10])
print(len(s), keep)
""",
    "garbage lists": """\
total = 0
keep = []
for i in range(3000):
    x = [j for j in range(200)]
    x.append([i, str(i)])
    total += len(x)
    if i % 100 == 0: keep.append(x[200])
print(total, keep)
""",
    "garbage objects": """\
class Node:
    def __init__(self, v, next):
        self.v = v
        self.next = next
def chain(n):
    h = None
    for i in range(n): h = Node(i, h)
    return h
kept = chain(300)
for i in range(200): chain(300)
t = 0
while kept:
    t += kept.v
    kept = kept.next
print(t)
""",
    "garbage cycles": """\
class A: pass
keep = {}
for i in range(30000):
    a = A()
    b = [a, i]
    a.b = b
    if i % 3000 == 0: keep[i] = a
print([keep[k].b[1] for k in sorted(keep)])
""",
    "garbage closures": """\
def make(n):
    x = [n] * 50
    return lambda: x[0]
keep = []
for i in range(20000):
    f = make(i)
    if i % 2000 == 0: keep.append(f)
print([f() for f in keep], f())
""",
    "garbage dicts": """\
keep = []
for i in range(3000):
    d = {}
    for j in range(30): d['k%d' % j] = [i, j]
    if i % 500 == 0: keep.append(d)
print([d['k29'] for d in keep])
""",
    "garbage exceptions": "def f(n):\n    if n == 0: raise ValueError('at the bottom', [n])\n    try:\n        f(n - 1)\n    finally:\n"
    "        x = [n] * 100\nn = 0\n"
    "for i in range(2000):\n    try:\n        f(8)\n    except ValueError as e:\n        n += 1\n"
    "print(n, e if n < 0 else 'done')\n".replace(
        "e if n < 0 else ", ""
    ),
    "growing list": """\
x = []
for i in range(60000): x.append(i)
y = x[:20000] + x[-20000:]
x = None
print(len(y), y[19999], y[20000], sum(y))
""",
    "garbage and wide data": """\
keep = [[i, [i, str(i)], {i: [i]}] for i in range(1500)]
deep = None
for i in range(3000): deep = [i, deep, [i]]
for i in range(3000): x = [i] * 300
print(len(keep), sum([k[0] + k[1][0] + k[2][k[0]][0] + len(k[1][1]) for k in keep]))
n = 0
while deep:
    n += deep[0] + deep[2][0]
    deep = deep[1]
print(n)
""",
    "growing string": """\
s = ''
for i in range(3000): s += str(i % 10)
print(s)
t = s * 30
print(len(t), t[-5:], t.find('90123456789x'), t.count('89'))
""",
    # the end of a script
    "uncaught": """\
print('before')
def f(x):
    return g(x)
def g(x):

    return x // 0
f(5)
print('after')
""",
    "uncaught in method": """\
class A:
    def __init__(self):
        self.go()
    def go(self):
        h = lambda: self.missing
        [h() for i in range(2)]
A()
""",
    "uncaught in class": "class A:\n    x = 1\n    y = [][x]\n",
    "uncaught after finally": """\
def f():
    try:
        raise KeyError('k')
    finally:
        print('fin')
try:
    f()
except ValueError:
    print('no')
finally:
    print('last')
""",
    "uncaught again": """\
def f():
    raise ValueError('first')
try:
    f()
except ValueError as e:
    print('caught', e)
    raise
""",
    "uncaught from handler": "try:\n    {}['a']\nexcept KeyError:\n    x = [1,\n      2,\n      3 // 0]\n",
    "uncaught own": """\
class Mine(Exception): pass



class Other(Mine):
    def __init__(self, a): self.a = a
try:
    raise Other(1)
except Other:
    pass
raise Mine('words', 5)
""",
    "uncaught own text": "class Mine(ValueError):\n    def __str__(self): return 'my text'\nraise Mine()\n",
    "uncaught name": "\n\n\nprint(1)\nmissing\n",
    "uncaught no message": "raise ValueError\n",
    "uncaught newline": "raise RuntimeError('two\\nlines')",
    "uncaught in big function": "def f(x):\n"
    + "    x += 1\n" * 80
    + "    # comment\n" * 90
    + "    x = x // 0\n    return x\n"
    + "\n" * 300
    + "f(1)\n",
    "uncaught type": "raise 5\n",
    "missing file": None,
    # mistakes in the code: nothing runs
    "indented first line": "  x = 1\nprint(x)\n",
    "late syntax error": "print('should not run')\nx = 1\nif x\n    print(x)\n",
}

SYNTAX = [
    "x = = 1", "x = 1 +", "print(1", "print 1", "x = [1, 2", "x = (1, 2]", "x = {1: 2", "x = {1: }", "def f(",
    "def f:\n    pass", "def (x): pass", "class: pass", "class 5: pass", "if 1 print(1)", "if: pass", "if 1:\nprint(1)", "  x = 1",
    "if 1:\n    x = 1\n  y = 2", "if 1:\n    x = 1\n      y = 2", "else: pass", "elif 1: pass", "try: pass", "try:\n    pass\nx = 1",
    "except: pass", "finally: pass", "for x [1]: pass", "for in [1]: pass", "for x in: pass", "while: pass", "while 1", "x = 'abc",
    'x = "abc', "x = '''abc", "x = 'a\nb'", "1 = x", "f() = 1", "a + b = 1", "None = 1", "'a' = 1", "(a, 1) = 2", "x += ", "x += y += 1",
    "f() += 1", "(a, b) += 1", "break", "continue", "return 1", "def f():\n    break", "class A:\n    return 1",
    "while 1:\n    def f():\n        continue", "x = 1 2", "x = a b", "x = 5a", "x = 0xg", "x = @", "x = $", "x = ?", "x = !a", "a !b",
    "x.5", "x.", "x = 1 if 2", "x = lambda", "x = lambda: ", "not", "x = not", "x = 1 not 2", "a is", "a in", "a and", "del", "del 5",
    "del f()", "del (f())", "del ()", "del a + b", "del (x for x in y)", "a.b() = 1", "() = 1", "(a if b else c) = 1", "[x for x in y] = 1",
    "-a = 1", "def f():\n    x = 1\n    global x", "def f(x):\n    global x", "nonlocal x", "def f():\n    nonlocal zz",
    "def f():\n    x = 1\n    nonlocal x", "def f(a, a): pass", "def f(a=1, b): pass", "def f(1): pass", "def f(*a, *b): pass",
    "f(a=1, 2)", "f(1=2)", "f(a.b=1)", "f(a=1, *x)", "{1: 2, 3}", "def f(): super().x", "f(,)", "f(1,,2)", "[1,,2]", "[,]", "(,)", "x[",
    "x[]", "x[1", "x[1:2", "x]", ")", "}", "[x for]", "[x for x]", "[x for x in]", "[for x in y]", "[x for x in y if]",
    "try: pass\nexcept: pass\nexcept ValueError: pass", "raise 1 2", "x = \\ 1", "x = 1 \\", "if 1:\n", "def f():\n",
    "class A:\n    def f(self):\n", "if 1:\n    # only a comment\n", "pass pass", "pass 1", "break 1", "a b c", "def f(): x = 1 y = 2",
    "if x = 1: pass", "print(x = = 1)", "True = 1", "x = (1", "if (1:\n    pass", "for 1 in [2]: pass", "for f() in [2]: pass",
    "x = 'a\\", "try:\n    pass\nelse:\n    pass", "class A(: pass", "for x in y z: pass", "return", "a, b += 1, 2", "*a",
    "def f(x, y=): pass", "a = 1 = 2", "if 1:\n\tx = 1\n  y = 1", "x = '\\x4'", "x = '\\xzz'",
]


class Programs:
    """Makes random scripts. Whole numbers are made as (text, largest size), to keep them small."""

    def __init__(self, rng):
        self.rng = rng
        self.numbers = ["a", "b", "c"]
        self.calls = []
        self.fresh = 0

    def name(self, start):
        self.fresh += 1
        return f"{start}{self.fresh}"

    def number(self, depth=2, risky=False):
        text, size = self.sized(depth, risky)
        return text

    def sized(self, depth, risky=False):
        rng = self.rng
        if depth == 0 or rng.random() < 0.15:
            if rng.random() < 0.4:
                n = rng.choice([0, 1, 2, 3, 5, 10, 17, 64, 100, 255, 1000])
                return (str(n) if rng.random() < 0.8 else hex(n)), n
            return rng.choice(self.numbers), 10000
        left, size = self.sized(depth - 1, risky)
        kind = rng.randrange(20)
        if kind < 12:
            right, other = self.sized(depth - 1, risky)
            op = rng.choice("+ - * + - * & | ^ // % // %".split())
            if op == "*" and size * other > 1 << 50:
                op = "-"
            if op in ("//", "%") and (not risky or rng.random() < 0.7):
                right = f"({right} or {rng.randrange(1, 9)})"
            return f"({left} {op} {right})", size * other if op == "*" else 2 * (size + other) + 2
        if kind == 12:
            return f"({left} {rng.choice(['<<', '>>'])} {rng.randrange(6)})", size * 32
        if kind == 13:
            return f"({rng.choice('-~+')}{left})", size + 1
        if kind == 14:
            right, other = self.sized(depth - 1, risky)
            return f"({left} if {self.condition(1)} else {right})", max(size, other)
        if kind == 15:
            right, other = self.sized(depth - 1, risky)
            return f"{rng.choice(['min', 'max'])}({left}, {right})", max(size, other)
        if kind == 16:
            return f"abs({left})", size
        if kind == 17:
            return f"len({self.string(1)})", 100000
        if kind == 18 and self.calls:
            return f"({rng.choice(self.calls)(self)} % 1000)", 1000
        return f"xs[{left} % len(xs)]" if risky else "(xs or [4])[0]", 10000

    def condition(self, depth=2):
        rng = self.rng
        kind = rng.randrange(10)
        if depth == 0 or kind < 4:
            return f"{self.number(1)} {rng.choice(['<', '>', '<=', '>=', '==', '!='])} {self.number(1)}"
        if kind == 4:
            return f"({self.condition(depth - 1)} {rng.choice(['and', 'or'])} {self.condition(depth - 1)})"
        if kind == 5:
            return f"(not {self.condition(depth - 1)})"
        if kind == 6:
            return f"{self.number(1)} {rng.choice(['in', 'not in'])} xs"
        if kind == 7:
            return f"{self.number(0)} {rng.choice(['<', '<='])} {self.number(0)} {rng.choice(['<', '<=', '!='])} {self.number(0)}"
        if kind == 8:
            return f"{self.word()} {rng.choice(['in', 'not in', '<', '==', '!='])} {self.string(1)}"
        return rng.choice(["xs", "s", "d", "a", "b"])

    def word(self):
        return repr("".join(self.rng.choice("abcxyz ,") for _ in range(self.rng.randrange(5))))

    def string(self, depth=1):
        rng = self.rng
        kind = rng.randrange(12)
        if depth == 0 or kind < 3:
            return rng.choice(["s", "t", self.word()])
        inner = self.string(depth - 1)
        return [
            f"({inner} + {self.string(depth - 1)})",
            f"({inner} * {rng.randrange(4)})",
            f"{inner}.upper()",
            f"{inner}.replace({self.word()}, {self.word()})",
            f"{inner}.strip()",
            f"{inner}[{rng.randrange(-4, 5)}:]",
            f"{inner}[:{rng.randrange(-4, 5)}]",
            f"str({self.number(1)})",
            f"('%d:%s' % ({self.number(1)}, {inner}))",
        ][kind - 3]

    def sequence(self, depth=1):
        """An expression for a list of whole numbers, all of them small."""
        rng = self.rng
        kind = rng.randrange(8)
        inner = "xs" if depth == 0 or rng.random() < 0.5 else self.sequence(depth - 1)
        return [
            inner,
            f"sorted({inner})",
            f"{inner}[{rng.randrange(-3, 4)}:]",
            f"[v % 97 for v in {inner}]",
            f"[v for v in {inner} if v {rng.choice('<>')} {rng.randrange(50)}]",
            f"({inner} + [{self.number(1)} % 1000])",
            f"list(range({rng.randrange(-3, 3)}, {rng.randrange(2, 9)}, {rng.randrange(1, 4)}))",
            f"[ord(c) for c in {self.string(1)}]",
        ][kind]

    def block(self, depth, loop, function, many=3):
        lines = []
        for _ in range(self.rng.randrange(1, many + 1)):
            lines += self.statement(depth, loop, function)
        return ["    " + line for line in lines]

    def statement(self, depth, loop, function):
        rng = self.rng
        kind = rng.randrange(28)
        name = rng.choice(["a", "b", "c"])
        if depth == 0 and kind >= 15:
            kind -= 15
        if kind < 3:
            return [f"{name} = {self.number()} % 10000"]
        if kind == 3:
            return [f"{name} {rng.choice(['+', '-', '|', '^', '&'])}= {self.number(1)} % 5000", f"{name} %= 10000"]
        if kind == 4:
            return [f"xs.append({self.number(1)} % 1000)"]
        if kind == 5:
            return [f"xs = {self.sequence()}[:20]"]
        if kind == 6:
            return [f"d[{rng.choice([self.number(1) + ' % 5', self.word()])}] = {self.number(1)}"]
        if kind == 7:
            return [f"s = {self.string()}[:30]"]
        if kind == 8:
            return [f"a, b = b, {self.number(1)} % 10000"]
        if kind in (9, 10):
            return [
                "print("
                + rng.choice([self.number(), self.condition(), "repr(" + self.string() + ")", self.sequence(), "sorted(d.values())"])
                + ")"
            ]
        if kind == 11 and loop:
            return [f"if {self.condition(1)}:", f"    {rng.choice(['break', 'continue'])}"]
        if kind == 12 and function:
            return [f"if {self.condition(1)}:", f"    return {self.number(1)}"]
        if kind == 13:
            return (
                [
                    f"if {self.condition(1)}: raise {rng.choice(['ValueError', 'KeyError', 'IndexError', 'Stop'])}"
                    f"({rng.choice([self.number(1), self.word()])})"
                ]
                if function == "risky"
                else ["pass"]
            )
        if kind < 15:
            return [f"print('at', a, b, c, {self.number(0)})"]
        if kind < 19:
            lines = [f"if {self.condition()}:"] + self.block(depth - 1, loop, function)
            while rng.random() < 0.3:
                lines += [f"elif {self.condition()}:"] + self.block(depth - 1, loop, function)
            return lines + (["else:"] + self.block(depth - 1, loop, function) if rng.random() < 0.5 else [])
        if kind < 22:
            i = self.name("i")
            over = rng.choice(
                [
                    f"range({rng.randrange(1, 5)})",
                    f"range({rng.randrange(6)}, {rng.randrange(6)}, {rng.choice([-2, -1, 1, 2])})",
                    "xs[:4]",
                    f"[ord(ch) for ch in s[:{rng.randrange(1, 5)}]]",
                ]
            )
            head = rng.choice([f"for {i} in {over}:", f"for {i}, c in enumerate({over}):", f"for {i}, c in zip({over}, xs[-3:]):"])
            self.numbers.append(i)
            lines = [f"{i} = 0", head] + self.block(depth - 1, True, function)
            self.numbers.pop()
            return lines
        if kind < 24:
            i = self.name("w")
            self.numbers.append(i)
            lines = [
                f"{i} = 0",
                f"while {i} < {rng.randrange(1, 5)}{rng.choice(['', ' and ' + self.condition(1)])}:",
                f"    {i} += 1",
            ] + self.block(depth - 1, True, function)
            self.numbers.pop()
            return lines
        handlers = []
        for caught in rng.sample(["ValueError", "(KeyError, IndexError)", "ZeroDivisionError", "Stop", "Exception"], rng.randrange(1, 4)):
            handlers += [f"except {caught} as e:", "    print('caught', repr(e))"] + self.block(depth - 1, loop, function, 1)
            if caught == "Exception":
                break
        lines = ["try:"] + self.block(depth - 1, loop, function) + [f"    print({self.number(2, risky=True)})"]
        lines += [
            rng.choice(["    [][1]", "    1 // 0", "    {}[a]", "    raise Stop(b)", "    raise ValueError(s)", "    print('no error')"])
        ]
        lines += handlers + (["else:"] + self.block(depth - 1, loop, function, 1) if rng.random() < 0.3 else [])
        # a break or return in "finally" would hide an exception, which is worth trying too
        return lines + (["finally:"] + self.block(depth - 1, loop, function, 1) if rng.random() < 0.4 else [])


def start(rng):
    return [
        "class Stop(Exception): pass",
        f"a, b, c = {rng.randrange(100)}, {rng.randrange(-50, 50)}, {rng.randrange(3)}",
        f"xs = {[rng.randrange(100) for _ in range(rng.randrange(6))]}",
        f"s, t = {rng.choice(['one two', 'x', 'a,b,,c', ''])!r}, 'text'",
        "d = {'k': 1}",
    ]


def random_program(rng):
    """Nested statements of all kinds."""
    made = Programs(rng)
    lines = start(rng)
    for _ in range(rng.randrange(4, 9)):
        lines += made.statement(3, False, None)
    return "\n".join(lines + ["print(a, b, c, xs, repr(s), sorted(d.values()))"]) + "\n"


def random_functions(rng):
    """Functions that call each other, with every kind of parameter. Some calls are wrong, and some exceptions aren't caught."""
    made = Programs(rng)
    lines, known = start(rng), []
    for n in range(rng.randrange(2, 5)):
        needed, optional, star = rng.randrange(3), rng.randrange(3), rng.random() < 0.3
        names = [f"p{i}" for i in range(needed + optional)]
        parameters = names[:needed] + [f"{name}={rng.randrange(50)}" for name in names[needed:]] + (["*rest"] if star else [])
        made.numbers, made.calls = ["a", "b", "c"] + names + ["len(rest)"] * star, list(known)
        body = [
            "    a, b, c, xs, s, d = " + ", ".join([(names + ["1", "2", "3"])[0], "2", rng.choice(names + ["3"]), "[4, 5, 6]", "t", "{}"])
        ]
        if rng.random() < 0.4:
            body += ["    global total", "    total += 1"]
        for _ in range(rng.randrange(1, 5)):
            body += ["    " + line for line in made.statement(1, False, rng.choice(["risky", "calm"]))]
        if rng.random() < 0.3:
            body += [
                "    def inner(z=1):",
                "        nonlocal b",
                f"        b = (b + z) % {rng.randrange(5, 99)}",
                f"        return {rng.choice(['b', 'b + z', 'c'])}",
                "    print(inner(), inner(5), b)",
            ]
        lines += [f"def f{n}({', '.join(parameters)}):"] + body + [f"    return {made.number()}"]

        def call(made, n=n, needed=needed, optional=optional, star=star, names=names):
            count = needed + rng.randrange(optional + 1)
            if star and rng.random() < 0.5:
                count = needed + optional + rng.randrange(3)
            values = [made.number(0) for _ in range(count)]
            by_name = rng.randrange(min(count, len(names)) + 1) if count <= len(names) and rng.random() < 0.5 else 0
            if by_name:
                values = values[: count - by_name] + rng.sample(
                    [f"{name}={value}" for name, value in zip(names[count - by_name : count], values[count - by_name :])], by_name
                )
            elif rng.random() < 0.2:
                return f"f{n}(*[{', '.join(values)}])"
            return f"(f{n}({', '.join(values)}) or 0)"
        known.append(call)
    lines.append("total = 0")
    made.numbers = ["a", "b", "c"]
    for _ in range(rng.randrange(3, 7)):
        call = rng.choice(known)(made)
        if rng.random() < 0.3:
            call = f"f{rng.randrange(len(known))}("
            call += ", ".join(rng.choice(["1", "2", "a", "p0=3", "p1=4", "q=5"]) for _ in range(rng.randrange(5))) + ")"
            parts = call[3:-1].split(", ")
            call = call[:3] + ", ".join([p for p in parts if "=" not in p] + sorted({p for p in parts if "=" in p})) + ")"
        if rng.random() < 0.1:
            lines.append(f"print({call})")
        else:
            lines += ["try:", f"    print({call})", "except Exception as e:", "    print(repr(e))"]
    return "\n".join(lines + ["print(total)"]) + "\n"


def random_classes(rng):
    """A few classes that inherit from each other, and objects that use them."""
    methods = ["m0", "m1", "m2"]
    special = {
        "__str__": "return 'str of ' + str(self.v)",
        "__repr__": "return '<%s %r>' % (self.tag, self.v)",
        "__eq__": "return isinstance(o, K0) and self.v == o.v",
        "__lt__": "return self.v < o.v",
        "__add__": "return self.v + (o if isinstance(o, int) else o.v)",
    }
    lines, count = [], rng.randrange(2, 5)
    parents = {}
    for k in range(count):
        parents[k] = rng.choice([None, k - 1, rng.randrange(k)]) if k else None
        lines.append(f"class K{k}{'' if parents[k] is None else f'(K{parents[k]})'}:")
        if k == 0 or parents[k] is None or rng.random() < 0.4:
            lines.append(f"    tag = 'K{k}'")
        if parents[k] is None:
            lines += ["    def __init__(self, v=3):", f"        self.v = v + {k}", "        self.log = []"]
        elif rng.random() < 0.5:
            lines += [
                f"    def __init__(self, v={rng.randrange(9)}, w=1):",
                f"        super().__init__(v * {rng.randrange(1, 4)})",
                "        self.w = w",
            ]
        for m in methods:
            if parents[k] is None and m == "m0" or rng.random() < 0.45:
                lines.append(f"    def {m}(self, x=1):")
                options = [
                    f"return self.v * x + {k}",
                    f"self.v += x\n        return 'K{k}.{m}'",
                    "self.log.append((x, self.tag))\n        return self.log",
                ]
                if m != "m0":
                    options.append(f"return [self.{rng.choice(methods[:methods.index(m)])}(x + 1)]")
                if parents[k] is not None:
                    options += [f"return ('K{k}', super().{m}(x))"] * 2
                lines.append("        " + rng.choice(options))
        lines.append("    pass")
        for name, body in special.items():
            if name == "__repr__" and parents[k] is None or rng.random() < 0.3:  # without it, an object prints its address
                lines += [f"    def {name}(self{'' if name in ('__str__', '__repr__') else ', o'}):", "        " + body]
    lines += [
        f"x = [{', '.join(f'K{rng.randrange(count)}({rng.choice(["", "1", "5", "v=2", "2, 3"])})' for _ in range(3))}]".replace(
            "2, 3", "2"
        )
    ]
    o = lambda: f"x[{rng.randrange(3)}]"
    script = "\n".join(lines) + "\n"
    uses = []
    for _ in range(18):
        uses.append(
            rng.choice(
                [
                    f"{o()}.{rng.choice(methods)}({rng.choice(['', '2', 'x=7'])})",
                    f"{o()}.{rng.choice(['v', 'w', 'tag', 'log', 'zz'])}",
                    f"{o()} + {o()}",
                    f"{o()} + {rng.randrange(9)}",
                    f"{o()} < {o()}",
                    f"{o()} == {o()}",
                    f"{o()} != {o()}",
                    f"str({o()})",
                    f"repr({o()})",
                    "x",
                    f"isinstance({o()}, K{rng.randrange(count)})",
                    f"{o()} in x[1:]",
                    "[i.v for i in x]",
                    "sorted(x)",
                    f"K{rng.randrange(count)}.{rng.choice(methods)}({o()})",
                    f"K{rng.randrange(count)}.tag",
                    f"K{rng.randrange(count)}(1, 2).v",
                ]
            )
        )
    return attempts(script, *uses)


VALUES = [
    "None", "True", "False", "0", "1", "3", "-2", "'a'", "''", "'ab'", "'%d'", "'%s'", "[]", "[1]", "[1, 'a']", "()", "(1,)",
    "(3, 1)", "{}", "{'a': 1}", "{1: []}", "f", "A", "obj", "len", "ValueError('q')",
]
PRINTABLE = [v for v in VALUES if v not in ("f", "A", "obj", "len")]  # the others would print their address


def random_mistakes(rng):
    """Operators, subscripts, builtins and methods with operands of any kind."""
    def value():
        return rng.choice(VALUES)
    found = []
    for _ in range(25):
        kind = rng.randrange(10)
        if kind < 5:
            op = rng.choice("+ - * // % & | ^ << >> < > <= >= == != in and or is".split() + ["not in", "is not"])
            left, right = value(), value()
            if op in ("is", "is not"):
                right = "None"
            if op == "%":
                right = rng.choice(PRINTABLE)
            text = f"{left} {op} {right}"
        elif kind == 5:
            text = f"{rng.choice(['-', '+', '~', 'not '])}{value()}"
        elif kind == 6:
            text = f"({value()})[{rng.choice(PRINTABLE + ['1:', ':-1', '0:1'])}]"
        elif kind == 7:
            text = f"{rng.choice(['len', 'abs', 'min', 'max', 'sum', 'sorted', 'list', 'tuple', 'bool', 'int', 'ord'])}({value()})"
        elif kind == 8:
            methods = ["append", "pop", "get", "join", "split", "remove", "keys", "upper", "find", "startswith", "extend", "x", "strip"]
            text = f"({value()}).{rng.choice(methods)}({rng.choice(PRINTABLE)})"
        else:
            text = f"isinstance({value()}, {rng.choice(['int', 'str', 'list', 'A', '(int, str)', 'Exception', value()])})"
        # show whether a value came back, as functions and such would print their address
        found.append(f"show({text})")
    return attempts(
        "def f(): pass\nclass A: pass\nobj = A()\ndef show(v):\n"
        "    if isinstance(v, dict): return sorted(v.values()) if len(v) == 1 else len(v)\n"
        "    return v if v is None or isinstance(v, (int, str, list, tuple, bool, Exception)) and not hidden(v) else 'something'\n"
        "def hidden(v): return isinstance(v, (list, tuple)) and (f in v or A in v or obj in v or len in v)",
        *found,
    )


def random_strings(rng):
    letters = rng.choice(["ab", "ab ", "abc,", "aA1 -"])

    def text(longest):
        return repr("".join(rng.choice(letters) for _ in range(rng.randrange(longest + 1))))
    found = []
    for _ in range(25):
        s = text(14)
        at = lambda: rng.choice(["", str(rng.randrange(-16, 17))])
        found.append(
            rng.choice(
                [
                    f"{s}.split({rng.choice(['', text(2)])})",
                    f"{s}.replace({text(2)}, {text(3)})",
                    f"{s}.find({text(2)})",
                    f"{s}.count({text(2)})",
                    f"{s}.strip({rng.choice(['', text(2)])})",
                    f"{s}.startswith({text(2)})",
                    f"{s}.endswith({text(2)})",
                    f"{s}[{at()}:{at()}]",
                    f"{s}[{rng.randrange(-16, 17)}]",
                    f"{text(3)}.join({s}.split({text(1)}))",
                    f"{text(3)}.join({s})",
                    f"({s} + {text(3)}) * {rng.randrange(4)}",
                    f"{s} {rng.choice(['<', '<=', '==', '!=', '>', 'in', 'not in'])} {text(14)}",
                    f"{s}.upper(), {s}.lower()",
                    f"sorted({s})",
                    f"repr({s} + chr({rng.randrange(128)}))",
                    f"int({repr(rng.choice(['', ' ', '-']) + str(rng.randrange(10**rng.randrange(1, 18))) + rng.choice(['', ' ', 'a']))})",
                ]
            )
        )
        if rng.random() < 0.3:
            flags, width, kind = rng.choice(["", "-", "0", "+", " "]), rng.choice(["", "1", "4", "12"]), rng.choice("ddsrxXc")
            if kind in "src" and flags not in ("", "-"):
                flags = ""
            argument = (
                text(4)
                if kind in "sr"
                else (
                    str(rng.randrange(-(10 ** rng.randrange(1, 15)), 10 ** rng.randrange(1, 15)))
                    if kind == "d"
                    else str(rng.randrange(33, 127))
                )
            )
            found.append(f"'<%{flags}{width}{kind}>%s' % ({argument}, {text(3)})")
    return attempts("", *found)


def random_containers(rng):
    """A list and a dict that change many times."""
    lines = [f"x = {[rng.randrange(20) for _ in range(rng.randrange(8))]}", "y = x", "d = {}"]
    made = []
    for _ in range(30):
        n, at = rng.randrange(20), rng.randrange(-9, 10)
        key = rng.choice([str(rng.randrange(6)), repr(rng.choice("pqr")), f"({rng.randrange(2)}, 'z')"])
        made.append(
            rng.choice(
                [
                    f"x.append({n})",
                    "x.pop()",
                    f"x.pop({at})",
                    f"x.insert({at}, {n})",
                    f"x.remove({n})",
                    "x.sort()",
                    "x.sort(reverse=True)",
                    "x.reverse()",
                    f"x.extend([{n}, {at}])",
                    f"x[{at}] = {n}",
                    f"del x[{at}]",
                    f"x += [{n}]",
                    f"x = x[{at}:] + x[:{at}]",
                    f"print(x.index({n}))",
                    f"print(x.count({n}), {n} in x)",
                    "x = [v for v in x if v % 3]",
                    f"x *= {rng.choice([1, 1, 2])}\nx = x[:20]",
                    "x = sorted(x, key=lambda v: -v)",
                    "print(min(x), max(x), sum(x))",
                    f"d[{key}] = {n}",
                    f"d[{key}] = x[:2]",
                    f"del d[{key}]",
                    f"print(d[{key}])",
                    f"print(d.get({key}), d.get({key}, {n}))",
                    f"print(d.pop({key}))",
                    f"print(d.pop({key}, 'none'))",
                    f"print({key} in d, len(d))",
                    "print(len(list(d.items())), len(list(d.keys())))",
                    "print(x == y, x is y, x < [5])",
                    f"for i, v in enumerate(x): x[i] = (v + {n}) % 20",
                    "print(list(zip(x, 'abc')), tuple(x))",
                ]
            )
        )
    for number, statement in enumerate(made):
        lines += ["try:"] + ["    " + line for line in statement.split("\n")] + ["except Exception as e:", f"    print({number}, repr(e))"]
        if number % 5 == 4:
            lines.append("print(x, sorted([str(k) for k in d]))")
    return "\n".join(lines) + "\n"


def random_syntax_error(rng):
    """A program with a mistake on one line."""
    lines = random_program(rng).split("\n")[:-1]
    n = rng.randrange(5, len(lines))
    line = lines[n]
    indent = line[:len(line) - len(line.lstrip())]
    wrong = [
        line + ")",
        line + " ]",
        indent + "x = (",
        line + " 5 5",
        indent + "= " + line.strip(),
        indent + "1 + = 2",
        indent + "x = 'open",
        indent + "return 1" if indent == "" else indent + "def :",
        " " + line if n and lines[n - 1][-1] != ":" else line + "$",
        indent + "f(1) = 2",
        indent + "for in x: pass",
        indent + "x = 1 +",
        indent + "else:",
        indent + "a b",
        indent + "[1, 2",
    ]
    if line.endswith(":"):
        wrong += [line[:-1]] * 4
    if "(" in line:
        at = line.rindex(")") if ")" in line else len(line)
        wrong += [line[:at] + line[at + 1:]] * 2
    lines[n] = rng.choice(wrong)
    return "\n".join(lines) + "\n"


def cases(kind):
    yield from FIXED.items()
    for n, text in enumerate(SYNTAX):
        yield f"syntax {n}", "print('not run')\n" + text + ("" if n % 2 else "\n")
    random_kinds = [
        ("program", random_program, 50),
        ("functions", random_functions, 40),
        ("classes", random_classes, 35),
        ("mistakes", random_mistakes, 35),
        ("strings", random_strings, 25),
        ("containers", random_containers, 25),
        ("syntax error", random_syntax_error, 18),
    ]
    first = {"check": 31}[kind]
    for n, (name, make, count) in enumerate(random_kinds):
        rng = random.Random(first + n)
        for i in range(count):
            yield f"{name} {i}", make(rng)


def write(path, script):
    if script is not None:
        with open(os.path.join(path, "script.py"), "w", newline="") as f:
            f.write(script)


def command(program, path):
    return [program, "script.py"], path
