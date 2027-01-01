import subprocess,random,os,glob,sys,re
from concurrent.futures import ThreadPoolExecutor as P
T='/tmp/claude-0/s/458575124780/scratchpad/k/tree-sitter-boil/'
random.seed(int(sys.argv[1]));N=int(sys.argv[2])
cs=glob.glob(T+'tools/cases/*/')
F={'.c':[], '.py':[]};Q={'.c':[], '.py':[]}
for c in cs:
  for f in os.listdir(c):
    e=os.path.splitext(f)[1]
    if e in('.c','.h','.py'):
      e='.py' if e=='.py' else '.c'
      F[e].append(c+f)
      if os.path.exists(c+'query'):Q[e].append(open(c+'query',errors='replace').read())
n='\\n'
X={'.py':r'''(MISSING identifier) @a|(MISSING ")") @a|(MISSING) @a|(expression/call) @x|(expression "x") @x|(expression (identifier) @y) @x|(call (foo))|(call (identifier) . ) @b|(call (.)) @c|(ERROR) @e|(_ !name) @a|(_ !bogus) @a|"bogus" @a|("\"" @q)|((identifier) @i (#eq? @i foo))|((identifier) @i (#eq? @zz "foo"))|((identifier) @i (#eq? @i "a\tb\n\r\0\x"))|(block . (_) @f)|(block (_) @l .)|(block (_)* @l . (_) @m .)|(block (_)+ @m)|(module (_)? @a (_) @b)|[(if_statement) (for_statement)]* @s|(argument_list "," @c . (_) @d)|(block [(expression_statement) (pass_statement)] @z .)|(comment)+ @c|(assignment left: (_) @l right: (_)? @r)|(primary_expression) @p|(block . (string (string_content)) @a)|(call function: (attribute object: (identifier)? @o attribute: (_) @a))|(module "foo)|(module (#eq a))|((module) (comment))|[ ] @a|(function_definition !return_type name: (_) @n)|(_ (_ (_) @d .) .) @u|(binary_operator left: (binary_operator) @x)|(expression/foo) @a|(identifier/call) @a|(call/identifier) @a|(block ((expression_statement) @a . (expression_statement) @b)+)|(string) @a @b @c|(module . (comment)* @d . (_) @e)''',
'.c':r'''(MISSING ";") @a|(MISSING identifier) @a|(MISSING) @a|(expression/call_expression) @a|(statement (identifier)) @a|(expression (identifier) @i) @a|(type_specifier) @t|(ERROR (_) @e)|(compound_statement . (_) @f)|(compound_statement (_) @l . "}")|(declaration !type) @a|(declaration declarator: (_) @d type: (_) @t)|(call_expression arguments: (argument_list (_) @a . )) |(call_expression (if_statement)) @a|(_ "(" @o ")" @c)|(compound_statement (_)+ @l)|((comment)+ @c . (_) @d)|[(identifier) (number_literal)] @x|(field_expression field: (_) @f)|(function_definition declarator: (function_declarator declarator: (_) @n parameters: (parameter_list (_)* @p)))|(declaration (init_declarator value: (_)? @v) @i)|(_ (_ . (_) @a)) @u|("if" . (_) @c)|(#eq? 1)|((identifier) @a (#match? @a "^x\n") (#x! y))|(preproc_include path: (_) @p)|(translation_unit (_)* @z .)|(statement/foo) @x|(declaration declarator: [(identifier) @a (pointer_declarator) @b])'''}
def atom(e,d=0):
  nt=NT[e]
  r=random.random()
  if d>2 or r<.3: s='('+random.choice(nt)+')' if r>.05 else '(_)'
  elif r<.4: s='['+' '.join(atom(e,d+1) for _ in range(random.randint(1,3)))+']'
  elif r<.45:s='_'
  else: s='('+random.choice(nt+['_']*8)+' '+random.choice(['','','. ','!'+random.choice(FD[e])+' '])+' '.join(random.choice(['','','',random.choice(FD[e])+': ','. '])+atom(e,d+1) for _ in range(random.randint(1,2)))+random.choice(['',' .'])+')'
  return s+random.choice(['','','','*','+','?'])+random.choice(['',' @a',' @b'])
NT={};FD={}
for e in F:
  t=' '.join(Q[e]);NT[e]=sorted(set(re.findall(r'\((\w+)',t)))or['_'];FD[e]=sorted(set(re.findall(r'(\w+):',t)))or['name']
jobs=[]
for i in range(N):
  e=random.choice(['.c','.py']);f=random.choice(F[e])
  r=random.random()
  q=random.choice(X[e].split('|')) if r<.35 else random.choice(Q[e]) if r<.55 else atom(e)+' @r'
  if r>.5 and random.random()<.1:
    k=random.randrange(len(q)+1);q=q[:k]+q[k+1:]
  if random.random()<.5:
    b=open(f,'rb').read();L=b.splitlines(True)
    for _ in range(random.randint(1,4)):
      if L:
        k=random.randrange(len(L)); z=L[k]
        if random.random()<.5: L[k]=b' '.join(w for w in z.split(b' ') if random.random()>.2)
        elif z: j=random.randrange(len(z)); L[k]=z[:j]+random.choice([b'(',b')',b'"',b'{',b'}',b';','é'.encode(),b'$',b'if '])+z[j:]
    f=T+'tools/fz/%d%s'%(i,e);open(f,'wb').write(b''.join(L))
  jobs.append((f,q))
def run(b,j):
  try:
    r=subprocess.run([T+b,j[0],j[1]],capture_output=True,timeout=5);return r.stdout,r.returncode
  except subprocess.TimeoutExpired:return 'TO'
def go(j):
  a=run('tools/orig/tree_print',j)
  if a=='TO' or a[1]<0:return
  c=run('workspace/tree_print',j)
  if c!=a and not(c!='TO' and a[1]>0 and c[1]>0):return j,a[1],c if c=='TO' else c[1],len(a[0]),len(c[0])
bad=[x for x in P(6).map(go,jobs) if x]
print(len(bad),'diffs of',N)
for b in bad[:12]:print(b[0][0][-22:],b[0][1][:160].replace(chr(10),' '),b[1:])
