import sys,os,random,subprocess,json,shutil
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,'..')
import cases as C
from check import run
O='../.original/'
B='/tmp/claude-0/s/458575124780/scratchpad/k/tree-sitter-advice/tools/work/'
rd=lambda p:open(O+p).read()
big=[('big1.c',rd('tree_print.c')),('big2.py',rd('lib_detect.py')),('big3.py',rd('test_tree_print.py')),('big4.c',rd('lib/src/stack.c')),('big5.h',rd('lib/src/subtree.h')),('big6.c',rd('grammars/python/src/scanner.c')),('big7.c',rd('lib/src/query.c'))]
small=list(C.FILES.items())+[('x.c',rd('example.c')),('x.py',rd('example.py'))]
small+= [('bad1.c','int a = (((1;\n}}}) foo( [ "abc\n int b;\n@@ $ ` int c() { if (x { y(; } \x01\x02 }\n'),
 ('bad2.py','if x\n  y = [1,,2\nz = )\nclass A(:\n\tdef\n\t  q = "abc\n$ ? ! \nfor in x:\n  pass\n'),
 ('bad3.c','\ufeffint \u00fc = 1;\n#if X\nint a;\n#elif Y\nint b\n#else\n}\n#endif\nvoid f(){ goto x; x: do {} while(0) }\n'),
 ('k.c','int f(a) int a; { return a; }\nunsigned long long x = sizeof(int*), *y[3];\nint (*fp)(int, ...) = &f;\n#ifdef A\n#define B(x) #x\n#endif\nT * b; a(b) c; (x)(y); for(;;);\nconst char *s = L"x" "y\\n" R"(z)";\nextern "C" { int q; }\nstruct S { int a:3; union { int b; float c; }; } __attribute__((packed));\n'),
 ('k.py','print >>f, "x"\nexec "a"\nmatch x:\n  case [1, *r] if r: pass\n  case {"a": b, **c}: pass\n  case _: pass\nx = f"""a{b}{{c}}{d!r:>{w}}"""\nasync def f[T](a, /, b: int=1, *, c) -> T: return (yield)\nwith (a as b, c): global q\ntype X = int\ndel a[1:2, ...]\nif (n := 3) is not None: print(a <= b < c not in d)\n'),
 ('deep.c','int f(){return '+'('*150+'1'+')'*150+';}\n'),('deep.py','x='+'['*150+']'*150+'\n'),
 ('rep.c','int a;\n'*700+'f(;\n'+'g(x, 1);\n'*300),('rep.py','a=1\n'*700+'f(;\n'+'g(x, 1)\n'*300),
 ('none','int x; /* c */'),('ctrl.c','int\ta\\\n=1;\r\nchar*s="\xff";\x0b\x0c int z;'),]
cq=C.C_QUERIES+C.BAD_QUERIES+['(MISSING identifier) @m','(MISSING ";") @m','(MISSING ")" @x)','(MISSING nope) @m','(_ (ERROR) @e)','(expression) @e','(statement) @s','(declaration (_declarator) @d)','(_declarator) @d','(statement/if_statement) @x','(expression/nope) @x','(identifier/expression) @x',
 '((identifier) @a (#eq? @a "x") (#set! foo "bar\\n\\t\\"") (#any-of? @a "b" c))','((identifier) @a (#eq? @zz "x"))','((identifier) @a #eq? @a)','((identifier) @a (#eq @a',
 '(translation_unit (_) @a (_) @b (_) @c)','(translation_unit . (_) @a . (_) @b)','(compound_statement (declaration)* @d . (return_statement) @r)',
 '(compound_statement [(declaration) (expression_statement)]* @d (return_statement)? @r)','(compound_statement ((declaration) @d . (expression_statement) @e)+)','(compound_statement ((_) @a ";"? @b)*)',
 '(call_expression function: [(identifier) @i (field_expression field: (_) @f)] arguments: (argument_list . (_)? @first (_)* @rest .))',
 '(if_statement condition: (_ (_) @c) consequence: (compound_statement "{" @o "}" @cl) !alternative) @i',
 '(function_definition type: _ @t declarator: (_ (_ (_) @deep)))','((_) @a . (_) @b . (_) @c)','(binary_expression ["+" "-" "*"] @op)','(binary_expression operator: _ @o)','(binary_expression left: (binary_expression left: (binary_expression) @x))',
 '[(identifier) (ERROR (_)* @in) (comment)+] @z','(_ _ @x .)','(_ . _ @x)','_ @x','"(" @p','(identifier)+ @i','((comment)+ @c (declaration) @d)','(init_declarator declarator: (_) @d value: [(number_literal) @n (string_literal (_)* @s) (_) @o])',
 '(identifier) @a @b @c @d','(identifier) @a.b-c_d.1','(a','[','[]','()','(_','"abc','"(" "','(identifier) @a )','?','(identifier)?? @x','(identifier)+* @x','. (identifier) @x','(identifier . ) @x','(number_literal (identifier)) @x','(if_statement left: (_)) @x','(translation_unit name: (_)) @x','(identifier !nope) @x','(identifier !left) @x','(if_statement (string_content)) @x','(parameter_list "(" . ")" ) @x','(parameter_list . "(" @o . (_) @x . ["," ")"] @n)','(field_declaration_list (field_declaration declarator: (_) @a) . (field_declaration) @b)','(string_literal . "\\"" @q)',
 '(declaration (init_declarator)+ @i) (declaration) @d (_ (declaration) @x (declaration) @y)','(preproc_include path: (_) @p) (preproc_def name: (_) @n value: (_)? @v)','(else_clause (if_statement) @ei)','; only comment','  ','[[(identifier) @a] [(number_literal)] @b]','[(if_statement)? (while_statement)] @s','((identifier))* @x','(identifier)@a(number_literal)@b','(compound_statement (_)+ @x . (_) @last .)','(_ (_ (_ (_) @x)* )+ )','(call_expression (argument_list ((_) @a . ","? @c)*))','("return" @r . (_) @v)','(translation_unit (function_definition (compound_statement (return_statement) @r)) @f)*']
pq=C.PY_QUERIES+C.BAD_QUERIES+['(MISSING identifier) @m','(MISSING ":") @m','(expression) @e','(primary_expression) @e','(_simple_statement) @e','(_compound_statement) @s','(expression/identifier) @e','(pattern/identifier) @e','(primary_expression/call) @e','(module (_) @a (_) @b)','(module . (_) @a . (_) @b)','(block . (_) @a (_)* @r .)',
 '(block [(return_statement) (expression_statement)]* @d (pass_statement)? @r)','(call function: [(identifier) @i (attribute attribute: (_) @f)] arguments: (argument_list . (_)? @first (_)* @rest .))','(function_definition !return_type name: (_) @n)','(string (string_start) @a (string_content)? @b (string_end) @c)','(string (interpolation (_) @i)* @s)','(class_definition body: (block (function_definition name: (_) @m)*)) @c',
 '(comparison_operator operators: _ @o)','(binary_operator operator: "+" @p)','["def" "class" ":" "="] @k','((identifier) @a . "=" . (_) @b)','(assignment left: (_) @l right: (_) @r) (call) @c (_ (call) @d)','(parameters [(identifier) (default_parameter name: (_) @n)]* @p)','(if_statement consequence: (_ (_) @x) alternative: (_)* @y) @z','((expression_statement) @a . (expression_statement) @b . (expression_statement) @c)','(argument_list ((_) @a . ","? @c)*)','(list_comprehension body: (_) @b (for_in_clause left: (_) @l right: (_) @r)+)','(identifier) @a @b @c @d','_ @x','(_ (ERROR) @e)','(ERROR (identifier)+ @i)','(MISSING) @m','(dotted_name (identifier) @first . (identifier) @second)','(except_clause (_)* @x)','(as_pattern (_) @a alias: (_) @b)','(block . (_) @x) (block (_) @y .)']
rng=random.Random(int(sys.argv[1])); L=[]
for n,t in big:
    qs=pq if n.endswith('py') else cq
    for q in rng.sample(qs,8 if n!='big7.c' else 3): L.append((n,t,q))
    L.append((n,t,'(_) @any'))
allq=[(q,'c') for q in cq]+[(q,'py') for q in pq]
for q,l in allq:
    fs=[f for f in small if f[0].endswith('.py')==(l=='py')]
    for n,t in rng.sample(fs,2): L.append((n,t,q))
for n,t in small: L.append((n,t,'(_) @any (ERROR) @e (MISSING) @m'))
for i in range(int(sys.argv[2])):
    l=rng.choice(['c','py']); q=C.random_query(rng,l) if rng.random()<.6 else rng.choice(pq if l=='py' else cq)+' '+rng.choice(pq if l=='py' else cq) 
    L.append(('file.'+l,C.Source(rng,l).file(),q))
shutil.rmtree(B+'cases',1); os.makedirs(B+'cases'); D=B+'cases/'
ids=[]
def do(a):
    i,(n,t,q)=a; d=D+'e%04d'%i; os.mkdir(d); C.write(d,(n,t,q)); r=[run(C,B+'orig',d) for _ in '12']
    if r[0]!=r[1] or r[0][0] not in(0,1): print('skip',n,q,r[0][0]); return
    ids.append((d,n,q,r[0]))
with ThreadPoolExecutor(4) as p: list(p.map(do,enumerate(L)))
for c in sorted(os.listdir('../cases')):
    d=os.path.abspath('../cases/'+c); ids.append((d,open(d+'/name').read(),open(d+'/query').read(),json.load(open('../expected/'+c+'.json'))))
rng.shuffle(ids)
# binary list: dir,name,query,status,len,out
import struct
with open('all.bin','wb') as f:
    for d,n,q,r in ids:
        o=r[1].encode('latin-1')
        for s in (d,n,q): b=s.encode()+b'\0'; f.write(struct.pack('<I',len(b))+b)
        f.write(struct.pack('<iI',r[0],len(o))+o)
print(len(ids),sum(1 for i in ids if i[3][0]==0))
