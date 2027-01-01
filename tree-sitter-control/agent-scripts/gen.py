import sys,os,random,glob,shutil
H=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,H)
import cases as C
os.makedirs(H+'/mine',exist_ok=True)
L=[]
def add(name,text,qs):
    p=f'{H}/mine/{name}'
    if text is not None: open(p,'wb').write(text if isinstance(text,bytes) else text.encode())
    for q in qs: L.append((p,q))
both=["(_ . (_) @a . (_) @b .)","(_ (_) @a (_)+ @b . (_) @c)","((_) @a . (_)* @b)","(MISSING \";\") @m","(MISSING identifier) @m","(ERROR (identifier) @x)","(ERROR) @e (identifier) @i",
"_ @x","(identifier) @a @b.c","((identifier) @a (#any-of? @a \"x\" \"y\") (#set! k \"v\"))","((identifier) @a (#eq? @zz \"x\"))","(identifier (identifier) @x)","((identifier)+ @i (#not-eq? @i \"a\\n\"))","(#eq? 1 2)",
"[(identifier) @a [(comment) @b \"(\" @c]]","((_ (_ (_ (_) @deep))))","(((comment)+ @c)+ (_) @n)","(_ \"(\" @o (_)* @i \")\" @c)","(comment)* @c (identifier) @i","[(identifier)","(a","(identifier) @a)","[] @x","(identifier) (","((identifier) @x (#eq? @x \"b\"","(identifier) @x . ","; only comment\n","\"(\" @x","\"\\n\" @x","(_ (_)? @x (_)? @y)","((_) @a (_) @b)","(_ (identifier)? @x . [\")\" \"]\" \";\" \",\"]? @y)","(_ _ @a . _ @b)","(MISSING) @m (ERROR) @e","(MISSING nope) @m","(_ !name !body) @x","((identifier) @a)+","((identifier) @a . \",\" . (identifier) @b)+","(_ ((identifier) @a . \",\"?)+ )"]
cq=C.C_QUERIES+C.BAD_QUERIES+both+["(expression) @x","(statement) @s","(type_specifier) @t","(_declarator) @x","(expression/nope) @x","(identifier/expression) @x","(expression/number_literal) @a (statement/if_statement) @b","(expression (identifier) @i)",
"(declaration type: (_) @t declarator: [(identifier) @a (init_declarator declarator: (_) @b value: (_) @v)])","(if_statement condition: (_) @c consequence: (_) @d !alternative)","(call_expression function: (identifier) @f arguments: (argument_list . (_) @a . \",\" . (_) @b))",
"(translation_unit (_) @top)","(translation_unit . (_) @top .)","(translation_unit (comment)* @c . (function_definition) @f)","(type_identifier) @t (field_identifier) @f","(compound_statement . (_) @a (_)* (_) @z .)","(struct_specifier name: (type_identifier)? @n body: (field_declaration_list (field_declaration declarator: (_) @d)*))","(number_literal (comment) @x)","(string_literal (string_content) @s)","(string_literal \"\\\"\" @q (escape_sequence)* @e)",
"(for_statement initializer: (_)? @i condition: (_)? @c update: (_)? @u body: (_) @b)","(binary_expression left: (binary_expression left: (_) @a) right: (_) @b) @c","(binary_expression operator: [\"+\" \"-\"] @op)","((declaration) @d . (declaration) @e . (_)? @f)","(identifier) @i (#match? @i \"^a\")","(parameter_list (parameter_declaration declarator: (_) @p) . \",\" @c (_) @q)","(switch_statement body: (compound_statement (case_statement (_)* @x)+))","nope: (identifier) @x","(call_expression type: (identifier) @x)","(return_statement (binary_expression (number_literal) @n)) @r",
"(compound_statement (declaration)* @d (expression_statement)+ @e (return_statement)? @r)","(((declaration) @a (_)) @b)"]
pq=C.PY_QUERIES+C.BAD_QUERIES+both+["(expression) @x","(_simple_statement) @x","(_compound_statement) @x","(primary_expression) @p","(primary_expression/identifier) @x","(expression/primary_expression) @x","(pattern) @p","(parameter) @p",
"(module (_) @t)","(module . (_) @a (_)* @m (_) @z .)","(string (string_start) @a (string_content)? @b (string_end) @c)","(string (interpolation expression: (_) @e type_conversion: (_)? @t format_specifier: (_)? @f))","(format_specifier) @f (escape_sequence) @e","(block (_) @last .)","(class_definition superclasses: (argument_list (_) @s)? body: (block (function_definition name: (_) @m)*))",
"(parameters (identifier)* @p . (default_parameter name: (_) @n value: (_) @v)? )","(argument_list (keyword_argument name: (_) @k value: (_) @v))","(if_statement condition: (_) @c consequence: (block . (_) @f) alternative: (_)* @a)","(assignment left: (_) @l !type right: (_) @r)","(comparison_operator operators: _ @op)","(for_statement left: (_) @l right: (_) @r body: (block (_)+ @b))","(attribute object: (attribute) @o attribute: (identifier) @a)","(call (identifier) @f (argument_list (call (identifier) @g)))","(dictionary (pair key: (_) @k value: (_) @v)+)","(decorator (_) @d) . (function_definition) @f","(_ body: (_) @b)","(function_definition \"async\"? @a \"def\" @d)","[\"if\" \"else\" \"def\" \":\"] @k","(expression_statement (string) @s) (ERROR)? @e"]
for n,t in C.FILES.items(): add(n,t,cq if n[-1] in'ch' else pq)
L.append((H+'/mine/missing.c','(identifier) @i'))
add('u.c','int \U0001F600x = 1; // \U0001F600 \u00e9\nint \u4e16 = "\u754c\\x41";\n'.encode()+b'int a\xff\xfe = \xc3; char *s = "\xf0\x9f\xff\xe4\xb8";\xe4',cq)
add('u.py','\ufeffdef \u4e16(\U00020000a):\n\treturn "\U0001F600"\n'.encode()+b'x = "\xff" + \xc3 + 1\n \xf0\x9f\n',pq)
add('misc.c','''#if A\nint a;\n#elif defined(B) && B > 2\nint b;\n#else\nint c;\n#endif\n#define F(x, ...) do { x; \\\n  y; } while (0)\n#ifdef Q\nvoid *(*fp)(int, char **);\n#endif\nunion u { unsigned long long a : 3; float b[3][4]; };\nextern "C" { int z; }\n__attribute__((packed)) struct s2 { int q; } v = { .q = 1, [2] = 3 };\nint k(a, b) int a; char b; { goto end; end: return sizeof(struct s2) + (a ? b : 0) ? L'x' : 0x1fUL; }\nint (*arr[3])(void) = { f, g };\r\nint m() { a b c; if (x) else y; ((((1+2)*3)-4)/5); return (T){1,2}; for (;;) ; do x(); while(1); *a->b.c[1](2)++; }\n'''*2,cq)
add('misc.py','''match x:\n    case [1, *_] if y:\n        pass\n    case {"a": b}:\n        print "x", 1\nglobal a\nx = """a\n\\x41 {b}"""\ny = f"""{x!r:>{w}.3} {{}} {y:%d}"""\nz = rb'\\d' "a" 'b'\nif a: b; c\nelse:\n  d\nlambda *a, **k: (yield)\ndef f[T](a: int, /, b, *, c: str = "x") -> T: ...\nclass A: pass\ntype X = int\ntry:\n  a\nexcept* E:\n  b\nwhile 1:\n\tif 2:\n\t\tbreak\n\t# c\n\telse:\n\t\tcontinue\nprint(a if b else c, *d, **e)\na[1:2, ::3] @ b // c ** -d\nx := 3\nassert (a :=\n  3), [\n 1,\n]\nexec "a"\nwith (a as b, c as d):\n  nonlocal q\n  # trailing\n'''*2,pq)
rng=random.Random(777123)
for i in range(1100):
    l=rng.choice(['c','py']);t=C.Source(rng,l).file();add(f'r{i}.{l}',t,[C.random_query(rng,l) for _ in range(2)]+([rng.choice(cq if l=='c' else pq),'(_) @a' if i%2 else '(ERROR) @e (_ (MISSING) @m)']))
S=L[:];S.sort(key=lambda x:hash(x)%7)
def big(l,n):
    o=''
    for _ in range(n): o+=C.Source(rng,l).file()+'\n'
    return o
add('big.c',big('c',120),["(_) @a","(identifier) @i . (_) @b","(compound_statement (_)* @s (return_statement) @r)","(ERROR) @e","(MISSING) @m"])
add('big.py',big('py',120),["(_) @a","(block (_)+ @b)","(ERROR) @e","(_ (identifier) @a (_) @b)"])
shutil.copy(H+'/../workspace/tree_print.c',H+'/mine/tp.c');L+=[(H+'/mine/tp.c',q) for q in cq[:20]]
Path=H+'/../workspace/'
for f in('query.c',):
    add(f,os.popen(f'git -C {Path} show $(git -C {Path} rev-list --max-parents=0 HEAD):lib/src/{f}').read(),["(_) @a","(function_definition declarator: (_) @d body: (compound_statement (_)* @s))"])
add('t.py',os.popen(f'git -C {Path} show $(git -C {Path} rev-list --max-parents=0 HEAD):test_tree_print.py').read(),pq[:20])
add('list.c','int a[]={'+'1,'*6000+'};\n'+'int x;'*3000,["(number_literal) @n","(translation_unit (declaration) @d .)"])
open(H+'/list','wb').write(b''.join(a.encode()+b'\0'+q.encode()+b'\0' for a,q in L));print(len(L))
