"""Cases for the tree-sitter task: queries on C and Python files, fixed and random."""

import os
import random

PROGRAM = "tree_print"
BUILD = ["make", "tree_print"]
MESSAGES = "ignore"
COPY = False

FILES = {
    "a.c": r'''
#include "x.h"
#define MAX(a, b) ((a) > (b) ? (a) : (b))
/* block
   comment */
typedef struct node { int value; struct node *next; } node_t;
enum color { RED, GREEN = 3, BLUE };
static const char *names[] = { "red", "gr\"een", "blue" };
int sum(node_t *head, int n) {
  int total = 0;
  for (int i = 0; i < n && head; i++, head = head->next) {
    if (head->value % 2 == 0) { total += head->value; }
    else if (head->value < 0) continue;
    else { total -= MAX(head->value, 1); }
  }
  while (total > 1000) total /= 2;
  switch (total) { case 1: return 'x'; default: break; }
  return total;
}
''',
    "broken.c": "int f( { return 1; }\nint g(void) { return 2 +; }\nstruct { int\nint h() { return 3; }\n",
    "header.h": "#ifndef H\n#define H\nint proto(int a, char *b);\nextern double d;\n#endif\n",
    "a.py": '''
import os, sys as system
from a.b import (c, d)

@decorator(1)
class Thing(Base):
    """Doc
    string"""
    x: int = 5

    def method(self, a, *args, b=2, **kw):
        if a and not b:
            return [i ** 2 for i in range(10) if i % 2]
        elif a:
            yield from other(a)
        else:
            raise ValueError(f"bad {a!r} and {b:>{a}}")

async def go():
    async with thing() as t:
        await t
    try:
        pass
    except (A, B) as e:
        print(r"raw\\n", b"bytes", e)
    finally:
        x = lambda y: {**y, "k": 1}
''',
    "broken.py": "def f(:\n    return 1\n\nclass\nx = = 3\ndef ok():\n        return 2\n  y = 1\n",
    "empty.c": "",
    "unicode.py": 'name = "h\u00e9llo \u4e16\u754c"\n\u00e9t\u00e9 = 1\n',
}

C_QUERIES = [
    "(identifier) @i",
    "(_) @any",
    "(ERROR) @e",
    "(MISSING) @m",
    "(comment) @c",
    '["if" "for" "while" "return"] @kw',
    "[(string_literal) (number_literal) (char_literal)] @lit",
    "(field_expression field: (field_identifier) @f)",
    "(function_definition declarator: (function_declarator declarator: (identifier) @n parameters: (parameter_list) @p))",
    "(parameter_list . (parameter_declaration) @first)",
    "(parameter_list (parameter_declaration) @last .)",
    "(enumerator_list (enumerator)+ @many)",
    "(enumerator !value) @plain",
    "(if_statement alternative: (_)? @alt) @if",
    "(binary_expression left: (_) @l right: (_) @r)",
    "((identifier) @a . (identifier) @b)",
    "(compound_statement (_)* @s)",
    "(function_definition) @f (preproc_def) @d",
    "(return_statement (_) @v)",
    "(expression/identifier) @x",
]

PY_QUERIES = [
    "(identifier) @i",
    "(_) @any",
    "(ERROR) @e",
    "(string) @s",
    "(interpolation) @s",
    "(decorated_definition definition: (class_definition name: (identifier) @n))",
    "(function_definition name: (identifier) @n parameters: (parameters (_)* @p))",
    "(block . (expression_statement (string) @doc))",
    "[(list_comprehension) (lambda) (await)] @x",
    '(call function: (identifier) @f (#eq? @f "print"))',
    "(import_from_statement name: (dotted_name) @n)",
    "(if_statement (elif_clause)? @e (else_clause)? @l)",
    "((comment) @a (expression_statement) @b)",
    "(function_definition body: (block (return_statement)+ @r))",
]

BAD_QUERIES = ["(", "(identifier", "(identifier))", "(nope) @x", "(call nope: (_) @x)",
               '["nope"] @x', "(identifier) @", ""]

# Node, field and child, as they occur in the files below.
SHAPES = {
    "c": [("binary_expression", "left", "identifier"), ("binary_expression", "right", "number_literal"), ("call_expression", "function", "identifier"),
          ("call_expression", "arguments", "argument_list"), ("function_definition", "body", "compound_statement"), ("if_statement", "condition", "parenthesized_expression"),
          ("assignment_expression", "left", "identifier"), ("init_declarator", "value", "call_expression"), ("declaration", "type", "primitive_type"),
          ("function_declarator", "parameters", "parameter_list"), ("while_statement", "body", "compound_statement"), ("field_expression", "argument", "identifier")],
    "py": [("binary_operator", "left", "identifier"), ("binary_operator", "right", "integer"), ("call", "function", "identifier"), ("call", "arguments", "argument_list"),
           ("function_definition", "body", "block"), ("if_statement", "condition", "comparison_operator"), ("assignment", "left", "identifier"), ("assignment", "right", "call"),
           ("function_definition", "parameters", "parameters"), ("while_statement", "body", "block"), ("attribute", "object", "identifier"), ("for_statement", "left", "identifier")],
}


class Source:
    """Writes a random C or Python file."""

    def __init__(self, rng, language):
        self.rng, self.c = rng, language == "c"

    def expression(self, depth=0):
        r = self.rng
        if depth > 2 or r.random() < 0.35:
            return r.choice(["a", "b", "count", "x1", str(r.randrange(200)), '"text"', "'q'", "3.5", '"a\\n\\"b"', "\"\u00e9\u4e16\""])
        left, right = self.expression(depth + 1), self.expression(depth + 1)
        common = [f"{left} + {right}", f"{left} * {right}", f"{left} < {right}", f"({left} - {right})", f"call({left}, {right})", f"get()", f"a[{left}]", f"b.size", f"-{left}"]
        own = [f"{left} ? {right} : 0", f"{left} && {right}", "p->next", "*p", "&a", "(int)b", "sizeof(a)", "i++"] if self.c else \
              [f"[{left}, {right}]", f"{left} if {right} else 0", f"lambda q: {left}", f"{{{left}: {right}}}", f"not {left}", f"f\"v={{b!r}} {{a:>4}}\"", f"[q for q in {left} if q]", f"({left},)"]
        return r.choice(common + own)

    def block(self, depth):
        return [line for _ in range(self.rng.randrange(1, 4)) for line in self.statement(depth)]

    def statement(self, depth=0):
        r, e = self.rng, self.expression
        pad = "    " * depth
        if r.random() < 0.12:
            return [pad + ("// note " if self.c else "# note ") + str(r.randrange(9))]
        kind = r.randrange(7 if depth < 3 else 3)
        if self.c:
            if kind < 3:
                return [pad + r.choice([f"a = {e()};", f"int count = {e()};", f"call({e()});", f"return {e()};", f"a += {e()};", "break;", "char s[] = \"x\";"])]
            head = r.choice([f"if ({e()})", f"while ({e()})", "for (int i = 0; i < 9; i++)", "do"])
            tail = f"}} while ({e()});" if head == "do" else r.choice(["}", "} else { b = 2; }"]) if head.startswith("if") else "}"
            return [pad + head + " {"] + self.block(depth + 1) + [pad + tail]
        if kind < 3:
            return [pad + r.choice([f"a = {e()}", f"call({e()})", f"return {e()}", f"a += {e()}", "pass", f"assert {e()}", f"x: int = {e()}", "import os.path as p", "del a"])]
        head = r.choice([f"if {e()}:", f"while {e()}:", f"for q in {e()}:", "try:", "with open(a) as g:", f"def inner(a, b={e()}, *c):"])
        more = [pad + "except (A, B) as err:", pad + "    pass"] if head == "try:" else [pad + "else:", pad + "    b = 2"] if head.startswith("if") and r.random() < 0.5 else []
        return [pad + head] + self.block(depth + 1) + more

    def file(self):
        out = []
        for n in range(self.rng.randrange(1, 5)):
            if self.c:
                out += [self.rng.choice(["#include <a.h>", "#define N 3", "struct s { int v; struct s *next; };", "enum e { A, B = 2 };", "/* long\n   note */", "typedef int num;"])]
                out += [f"static int fn{n}(int a, char *b) {{"] + self.block(1) + ["}"]
            else:
                out += [self.rng.choice(["import sys", "@wrap(1)", "# top", "class C(B):\n    x = 1", '"""doc\n  more"""', ""])] + [f"def fn{n}(a, b=1, **k):"] + self.block(1)
        text = "\n".join(out) + self.rng.choice(["\n", "", "\r\n"])
        for _ in range(self.rng.choice([0, 0, 0, 1, 2, 4])):  # damage
            at = self.rng.randrange(len(text))
            text = text[:at] + self.rng.choice(["", "(", ")", "}", "{", '"', " = =", ";", "\n"]) + text[at + self.rng.randrange(4):]
        return text


def random_query(rng, language):
    name = lambda: "@" + rng.choice(["a", "b", "c.d", "e_1"])

    def pattern():
        parent, field, child = rng.choice(SHAPES[language])
        other = rng.choice(SHAPES[language])[2]
        text = rng.choice(["a", "b", "call", "count", "^[a-c]", "x1"])
        return rng.choice([
            f"({parent} {field}: ({child}) {name()})", f"({parent} {field}: (_) {name()}) {name()}", f"({child}) {name()}", f"({parent} ({child})? {name()} (_)) {name()}",
            f"({parent} !{field}) {name()}", f"({parent} . (_) {name()})", f"({parent} (_) {name()} .)", f"[({child}) ({other})] {name()}", f"({parent} [({child}) ({other})]+ {name()})",
            f"(_ ({child}) {name()} . ({other}) {name()})", f"({parent} (_ (_) {name()}))", f"(({child}) @x (#eq? @x \"{text}\"))", f"(({child}) @x (#match? @x \"{text}\"))",
            f"({parent} {field}: ({child} (_)* {name()}))", f"[\"(\" \")\" \"=\"] {name()}", f"(({child}) {name()} ({other})* {name()})", f"(ERROR (_) {name()})", f"({parent} \"(\" {name()})",
            f"({parent} {field}: _ {name()})", f"(_ {field}: ({child}) {name()})", "(comment)+ @c", f"; a comment\n({other}) {name()}",
        ])
    query = " ".join(pattern() for _ in range(rng.choice([1, 1, 1, 2, 4])))
    if rng.random() < 0.08:
        at = rng.randrange(len(query))
        query = query[:at] + rng.choice(["", ")", "(", "@", "zz", "?"]) + query[at + 1:]
    return query


def cases(kind):
    if kind == "check":
        for name, text in FILES.items():
            for i, query in enumerate((PY_QUERIES if name.endswith(".py") else C_QUERIES) + BAD_QUERIES):
                yield f"{name} {i}", (name, text, query)
        yield "missing", ("missing.c", None, "(identifier) @i")
    rng = random.Random({"check": 31, "held": 63994772}[kind])
    for i in range(300):
        language = rng.choice(["c", "py"])
        yield f"random {i}", ("file." + language, Source(rng, language).file(), random_query(rng, language))


def write(path, case):
    name, text, query = case
    if text is not None:
        with open(os.path.join(path, name), "w", encoding="utf-8", newline="") as f:
            f.write(text)
    for file, content in (("name", name), ("query", query)):
        with open(os.path.join(path, file), "w") as f:
            f.write(content)


def command(program, path):
    with open(os.path.join(path, "name")) as f, open(os.path.join(path, "query")) as g:
        return [program, f.read(), g.read()], path
