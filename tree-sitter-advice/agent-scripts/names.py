exec(open('bulk.py').read().split("R=covdata()")[0].split("exec(src)")[0].replace("open('red.py').read()","open('red.py').read()")+"exec(src)")
import posixpath
mode='nm'; d=dirfor('n'); D=dead
def rk(f,dd): return bytes(c for c,x in zip(base[f],dd) if not x or c==10)
def kill(f,s,e): D[f][s:e]=b'\1'*(e-s)
# includes: keep the first in the order the compiler meets them
seen=set()
def walk(f,first):
    for m in re.finditer(rb'^[ \t]*#[ \t]*include[ \t]+([<"])([^>"]+)[>"]',base[f],re.M):
        if any(D[f][m.start():m.end()]): continue
        n=m.group(2).decode(); t=None
        for c in (posixpath.join(posixpath.dirname(f),n),'lib/src/'+n,'lib/include/'+n):
            c=posixpath.normpath(c)
            if c in base: t=c;break
        key=t or n
        if key in seen: 
            if first: kill(f,m.start(),m.end())
            continue
        seen.add(key)
        if t: walk(t,first)
walk('lib/src/lib.c',True)
for f in files:
    b=base[f]; N=nodes(f)
    for m in re.finditer(rb'^#pragma once.*$',b,re.M): kill(f,m.start(),m.end())
    for m in re.finditer(rb'^#ifdef __cplusplus\n[^\n]*\n#endif.*$',b,re.M): kill(f,m.start(),m.end())
    m=re.search(rb'^#ifndef (\w+)\s*?\n#define \1\b.*\n',b,re.M)
    if m and m.start()<1500 and f.endswith('.h') and b.rstrip().split(b'\n')[-1].startswith(b'#endif'): kill(f,m.start(),m.end()-1); kill(f,b.rindex(b'#endif'),len(b.rstrip()))
b=base['lib/src/parser.h']; m=re.search(rb'#ifndef TREE_SITTER_API_H_\n.*?\n#endif',b,re.S); m and kill('lib/src/parser.h',m.start(),m.end())
def compile_(): 
    for f in files: open(d+f,'wb').write(rk(f,D[f]))
    return subprocess.run(['gcc',*WARN,*INC,'-fmax-errors=0','lib/src/lib.c','tree_print.c',K+'gc.o',K+'gp.o',K+'gs.o','-o','p'],cwd=d,capture_output=True,text=True,errors='replace')
r=compile_(); print('includes',r.returncode,r.stderr[:1500])
# named top-level things
I=[]
for f in files:
    b=base[f]
    for x in nodes(f):
        t=b[x[0]:x[1]]
        if any(D[f][x[0]:x[1]]): continue
        nm=None
        if x[5] in('preproc_def','preproc_function_def'): nm=re.match(rb'#\s*define\s+(\w+)',t).group(1)
        elif x[5]=='function_definition': 
            m=re.search(rb'(\w+)\s*\(',t); nm=m and m.group(1)
        elif x[5]=='declaration' and (b[x[0]-1:x[0]] in(b'\n',b'')) and b'{' not in t and b'(' in t and b'=' not in t:
            m=re.search(rb'(\w+)\s*\(',t); nm=m and m.group(1)
            if nm==b'Array': nm=None
        elif x[5]=='type_definition' and b'enum' not in t: m=re.search(rb'(\w+)\s*;$',t); nm=m and m.group(1)
        if nm and 'preproc' in x[5]:
            e=b.find(b'\n',x[0])
            while b[e-1:e]==b'\\': e=b.find(b'\n',e+1)
            x[1]=e
        if nm and nm!=b'main' : I.append((f,x[0],x[1],nm.decode(),x[5]))
back=set()
for it in range(25):
    txt=b'\n'.join(rk(f,D[f]) for f in files).decode('latin-1'); txt=size.C_COMMENTS.sub(lambda m:'' if m.group(0)[0]=='/' else m.group(0),txt)
    W_=collections.Counter(re.findall(r'\w+',txt)); ch=0
    for f,s,e,nm,ty in I:
        if all(D[f][s:e]) or any(D[f][s:e]): continue
        own=len(re.findall(r'\b'+nm+r'\b',size.C_COMMENTS.sub(lambda m:'' if m.group(0)[0]=='/' else m.group(0),base[f][s:e].decode('latin-1'))))
        if W_[nm]<=own or (ty=='declaration' and nm not in back and f!='tree_print.c' and not (f.endswith('api.h') and nm in open(W+'tree_print.c').read())):
            kill(f,s,e); ch+=1
    r=compile_(); nb=0
    if r.returncode:
        for m in re.finditer(r'implicit declaration of function .(\w+)|.(\w+). undeclared|unknown type name .(\w+)',r.stderr):
            nm=next(g for g in m.groups() if g); back.add(nm)
        for f,s,e,nm,ty in I:
            if nm in back and any(D[f][s:e]) and ty!='function_definition': D[f][s:e]=bytes(e-s); nb+=1
    print(it,ch,nb,r.returncode)
    if r.returncode==0 and not ch: break
    if r.returncode and not nb: print(r.stderr[:1500]); break
if r.returncode==0 and all([p.wait()==0 for p in [subprocess.Popen([K+'runner',d+'p',K+'full%d.bin'%i],stdout=-3) for i in range(4)]]):
    for f in files:
        o=render(f,D[f])
        if o!=base[f]:
            o=b'\n'.join(l.rstrip() for l in o.split(b'\n')); o=re.sub(rb'\n\n+',b'\n\n',o); open(W+f,'wb').write(o)
    print('written')
