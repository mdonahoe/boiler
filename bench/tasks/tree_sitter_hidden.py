#!/usr/bin/env python3
"""
Hidden tests for the tree-sitter task.

Runs the original and the submitted tree_print on inputs the agent never saw
and compares stdout and whether each one failed.

Usage: tree_sitter_hidden.py ORIGINAL_DIR SUBMISSION_DIR
Prints JSON: {"passed": n, "total": n, "failures": [...]}
"""

import json
import os
import subprocess
import sys
import tempfile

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


def cases():
    for name in FILES:
        for query in (PY_QUERIES if name.endswith(".py") else C_QUERIES) + BAD_QUERIES:
            yield name, query
    yield "missing.c", "(identifier) @i"


def run(binary, name, query, cwd):
    try:
        result = subprocess.run([binary, name, query], cwd=cwd, capture_output=True, timeout=10)
    except subprocess.TimeoutExpired:
        return "timeout"
    return result.returncode, result.stdout


def main():
    original, submission = (os.path.abspath(p) for p in sys.argv[1:3])
    for directory in (original, submission):
        build = subprocess.run(["make", "tree_print"], cwd=directory, capture_output=True, text=True)
        if build.returncode != 0:
            total = len(list(cases()))
            print(json.dumps({"passed": 0, "total": total,
                              "failures": [f"build failed in {directory}: {build.stderr[-500:]}"]}))
            return
    failures = []
    total = 0
    with tempfile.TemporaryDirectory() as tmp:
        for name, text in FILES.items():
            with open(os.path.join(tmp, name), "w", encoding="utf-8") as f:
                f.write(text)
        for name, query in cases():
            total += 1
            expected = run(os.path.join(original, "tree_print"), name, query, tmp)
            actual = run(os.path.join(submission, "tree_print"), name, query, tmp)
            if expected != actual:
                failures.append(f"{name}: {query}")
    print(json.dumps({"passed": total - len(failures), "total": total, "failures": failures}))


if __name__ == "__main__":
    main()
