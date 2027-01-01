import sys,os,struct
sys.path.insert(0,'..')
import cases as C
from check import run
B=os.getcwd()+'/'; out=[]
a=C.FILES['a.c']; py=C.FILES['a.py']
L=[('a.c',a,q) for q in ['(parameter_list [(identifier) (parameter_declaration)] @x .)','(compound_statement [(return_statement) (if_statement) (break_statement)] @x .)','(compound_statement (return_statement)? @x .)','(parameter_list [(identifier) @a (parameter_declaration) @b (ERROR)] .)','(identifier . ) @x','(compound_statement (declaration)* @d (_)? @x .)','(compound_statement [(return_statement)+ (if_statement)]? @x .)','(compound_statement . [(declaration) (if_statement)]* @x . (_) @y .)']]
L+=[('a.py',py,q) for q in ['(block [(return_statement) (expression_statement)] @x .)','(argument_list [(string) (identifier)]? @x .)']]
for i,t in enumerate(L):
    d=B+'cases/z%d'%i; os.makedirs(d,exist_ok=True); C.write(d,t); r=run(C,B+'orig',d); print(r[0],len(r[1]),end=' ')
    for s in (d,t[0],t[2]): b=s.encode()+b'\0'; out.append(struct.pack('<I',len(b))+b)
    o=r[1].encode('latin-1'); out.append(struct.pack('<iI',r[0],len(o))+o)
x=b''.join(out)
for f in ('full0.bin','fast.bin'): y=open(f,'rb').read(); open(f,'wb').write(x+y)
