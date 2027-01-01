import sys; sys.argv=['x','none','0','zzz']
src=open('red.py').read().replace('\nmain()\n','\n').replace("mode=='cov'","False")
exec(src)
mode='bulk'
R=covdata(); its=[]
for f in files: its+=[x for x in items(f,R[f])]
S=set(range(len(its)))
def rk(f,dd):
    return bytes(c for c,x in zip(base[f],dd) if not x or c==10)
d=dirfor('b')
fn={}
for i,(g,f,rs) in enumerate(its):
    s,e=rs[0]; txt=base[f][s:e]
    if base[f][s-1:s]==b'\n' or s==0:
        h=txt.split(b'{')[0]; m=re.search(rb'(\w+)\s*\(',h)
        if m: fn.setdefault(m.group(1).decode(),[]).append(i)
print(len(its),len(fn))
def apply(S):
    for f in files: dead[f][:]=bytes(len(dead[f]))
    for i in S:
        for s,e in its[i][2]: dead[its[i][1]][s:e]=b'\1'*(e-s)
    for f in files: open(d+f,'wb').write(rk(f,dead[f]))
for rnd in range(60):
    apply(S); r=subprocess.run(['gcc',*WARN,*INC,'-fmax-errors=0','lib/src/lib.c','tree_print.c',K+'gc.o',K+'gp.o',K+'gs.o','-o','p'],cwd=d,capture_output=True,text=True,errors='replace')
    if r.returncode==0: break
    rem=set()
    for m in re.finditer(r'implicit declaration of function .(\w+)|undefined reference to .(\w+)|.(\w+). undeclared',r.stderr):
        for i in fn.get(m.group(1) or m.group(2) or m.group(3),[]): 
            if i in S: rem.add(i)
    if not rem:
      for m in re.finditer(r'^(\S+?):(\d+):\d+: error: (.*)',r.stderr,re.M):
        f=os.path.normpath(m.group(1)); l=int(m.group(2))
        if f not in base: continue
        L=base[f].split(b'\n'); pos=sum(len(x)+1 for x in L[:l-1])
        # enclosing function: remove non-function items in it
        a=l
        while a>0 and not re.match(rb'^[A-Za-z]',L[a-1]): a-=1
        b2=l
        while b2<len(L) and not L[b2-1].startswith(b'}'): b2+=1
        pa=sum(len(x)+1 for x in L[:a-1]); pb=sum(len(x)+1 for x in L[:b2])
        for i in S:
            if its[i][1]==f and its[i][2][0][0]>=pa and its[i][2][-1][1]<=pb: rem.add(i)
    if not rem: print(r.stderr[:1500]); break
    S-=rem
print('rounds',rnd,'left',len(S),'of',len(its),'run ok',runs(d))
# runtime bisect by groups
def okset(s):
    apply(s)
    return subprocess.run(['gcc',*WARN,*INC,'lib/src/lib.c','tree_print.c',K+'gc.o',K+'gp.o',K+'gs.o','-o','p'],cwd=d,capture_output=True).returncode==0 and runs(d)
if r.returncode==0 and not runs(d):
    good=set(); st=[sorted(S)]
    while st:
        t=st.pop()
        if okset(good|set(t)): good|=set(t)
        elif len(t)>1: h=len(t)//2; st+=[t[h:],t[:h]]
    S=good
apply(S)
for f in files:
    o=render(f,dead[f])
    if o!=base[f]:
        o=b'\n'.join(l.rstrip() for l in o.split(b'\n')); o=re.sub(rb'\n\n+',b'\n\n',o); open(W+f,'wb').write(o)
