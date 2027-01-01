import os,re,subprocess,sys,threading,time,random,shutil
H=os.path.dirname(os.path.abspath(__file__));W=H+'/../workspace'
END=float(sys.argv[1]);t0=time.time()
files=[f for f in subprocess.check_output(['git','-C',W,'ls-files','lib','tree_print.c'],text=True).split()]
S={f:open(f'{W}/{f}').read().split('\n') for f in files}   # f -> list of str|None
S={f:[l if l.strip() else None for l in v] for f,v in S.items()}
GW="-Werror=return-type -Werror=implicit-function-declaration -Werror=int-conversion -Werror=incompatible-pointer-types".split()
def text(L): return '\n'.join(l for l in L if l is not None)+'\n'
def clean(L):
    "parallel list of code without comments/strings"
    t='\n'.join('' if l is None else l for l in L)
    t=re.sub(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|//[^\n]*|/\*.*?\*/',lambda m:'\n'*m[0].count('\n') if m[0][0]=='/' else 'S'*len(m[0]),t,flags=re.S)
    return [x.strip() for x in t.split('\n')]
lists=open(H+'/list','rb').read().split(b'\0')[:-1];pairs=list(zip(lists[::2],lists[1::2]))
exp=open(H+'/exp','rb').read();E=[];p=0
while p<len(exp):
    n=int.from_bytes(exp[p+4:p+12],'little');E.append(exp[p:p+12+n]);p+=12+n
def wl(idx,name):
    open(f'{H}/{name}.list','wb').write(b''.join(pairs[i][0]+b'\0'+pairs[i][1]+b'\0' for i in idx))
    open(f'{H}/{name}.exp','wb').write(b''.join(E[i] for i in idx))
rng=random.Random(5)
special=[i for i,(a,q) in enumerate(pairs) if re.search(rb'/(misc|u|a|broken|unicode|empty)\.|missing',a)]
rnd=[i for i,(a,q) in enumerate(pairs) if re.search(rb'/r\d+\.',a)]
A=rng.sample(special,70)+rng.sample(rnd,60)+[i for i in range(len(pairs)) if b'missing.c' in pairs[i][0]];rng.shuffle(A)
A+=[i for i,(a,q) in enumerate(pairs) if re.search(rb'list\.c',a)][:1]
wl(A,'A')
n=len(pairs);B=[list(range(k,n,4)) for k in range(4)]
for k in range(4): wl(B[k],f'B{k}')
lock=threading.Lock();cached=[{} for _ in range(9)];hist=[]
def build(d,st,opt='-O0'):
    os.makedirs(f'{H}/w/{d}',exist_ok=True);c=cached[d]
    for f,L in st.items():
        t=text(L)
        if c.get(f)!=t:
            p=f'{H}/w/{d}/{f}';os.makedirs(os.path.dirname(p),exist_ok=True);open(p,'w').write(t);c[f]=t
    return subprocess.run(['gcc',opt,'-pipe',*GW,'-ftrivial-auto-var-init=pattern','-Dmain=tp_main','-Ilib/include','tree_print.c','lib/src/lib.c',*[f'{H}/o/{x}.o' for x in'hcps'],'-o','t'],cwd=f'{H}/w/{d}',stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0
env={**os.environ,'MALLOC_PERTURB_':'165'}
def run(d,name,lim):
    return subprocess.run(f'ulimit -v 4000000; exec ./t check {H}/{name}.list {H}/{name}.exp {lim}',shell=True,cwd=f'{H}/w/{d}',env=env,capture_output=True)
def test(d,st): return build(d,st) and run(d,'A',LIM).returncode==0
def apply(st,ed):
    new=dict(st)
    for (f,i),(old,nw) in ed.items():
        if new[f] is st[f]: new[f]=list(st[f])
        if new[f][i]!=old: return None
        new[f][i]=nw
    return new
def attempt(d,ed):
    global S
    base=S;new=apply(base,ed)
    if new is None: return False
    if not test(d,new): return False
    while True:
        with lock:
            if S is base: S=new;hist.append(ed);return True
            base=S
        new=apply(base,ed)
        if new is None or not test(d,new): return False
def cnt(st=None): return sum(1 for L in (st or S).values() for c in clean(L) if c)
def bal(c): return sum(map(c.count,'{(['))-sum(map(c.count,'})]'))
def stmt(C,i):
    d=0;n=len(C)
    if C[i].startswith('#'):
        while C[i].endswith('\\'): i+=1
        return i
    for j in range(i,min(n,i+1500)):
        c=C[j]
        if not c: continue
        d+=bal(c)
        if d<0: return None
        if d==0 and re.search(r'[;},:]\s*\\?$',c) :
            return j
        if d==0 and i==j and c.startswith(('case','default')): return j
    return None
def match(C,i):
    d=1
    for j in range(i+1,len(C)):
        c=C[j]
        for k,ch in enumerate(c):
            if ch=='{': d+=1
            elif ch=='}':
                d-=1
                if d==0: return j if k==0 else None
    return None
def gen(f,mode):
    L=S[f];C=clean(L);out=[]
    def rm(rs,ed=()):
        e={}
        for a,b in rs:
            for i in range(a,b+1):
                if L[i] is not None: e[(f,i)]=(L[i],None)
            if b>a or True:
                k=a-1
                while k>=0 and not C[k] and (L[k] is None or L[k].strip()[:1] in'/*'):
                    if L[k] is not None: e[(f,k)]=(L[k],None)
                    k-=1
        for i,t in ed: e[(f,i)]=(L[i],t)
        out.append((sum(1 for (x,i),v in e.items() if C[i] and not v[1]),e))
    for i,c in enumerate(C):
        if not c: continue
        if mode=='brace':
            if re.match(r'(\} *)?(if|for|while|else)\b',c) and c.endswith('{') :
                j=match(C,i)
                if not j: continue
                body=[k for k in range(i+1,j) if C[k]]
                if not body: continue
                b=body[0]
                if C[b].startswith('#') or C[b].endswith('\\'): continue
                isif=re.match(r'(if|for|while|else)\b',C[b])
                if stmt(C,b)!=body[-1]: continue
                if isif and C[j]!='}': continue
                if re.match(r'(const |static )?\w+ \**\w+( =|;|\[)',C[b]) and not C[b].startswith(('return','goto')): continue
                if C[j]=='}': nw=None
                elif C[j].startswith('} else'): nw=L[j].replace('}','',1)
                else: continue
                h=L[i].rstrip()
                if not h.endswith('{'): continue
                out.append((1,{(f,i):(L[i],h[:-1].rstrip()),(f,j):(L[j],nw)}))
            continue
        j=stmt(C,i)
        if j is not None: 
            rm([(i,j)])
        if j!=i and bal(c)==0 and c[0]!='}': rm([(i,i)])
        if c.endswith('{') and c[0]!='}' and re.match(r'(if|for|while|else|do|switch|\{)',c) or c[0]=='}' and 'else' in c and c.endswith('{'):
            j=match(C,i)
            if j is None: continue
            if c[0]=='}':
                rm([(i,j-1)])
                if C[j]=='}' : rm([(i,i)])
            elif C[j]=='}' or C[j].startswith('} while'): rm([(i,i),(j,j)])
            elif C[j].startswith('} else if'): rm([(i,j-1)],[(j,L[j].replace('}','',1).replace('else','',1))])
            elif C[j]=='} else {':
                k=match(C,j)
                if k and C[k]=='}': rm([(i,j),(k,k)]);rm([(i,i),(j,k)])
        elif re.match(r'(if|while|for) \($',c):  # multi-line condition
            d=0
            for j in range(i,len(C)):
                d+=sum(map(C[j].count,'('))-C[j].count(')')
                if d==0: break
            if C[j].endswith('{'):
                k=match(C,j)
                if k and C[k]=='}': rm([(i,j),(k,k)])
            m=re.search(r'(&&|\|\|)$',C[j-1])
        # conditions' trailing operator
        m=re.search(r'\s*(&&|\|\|)$',c)
        if m:
            k=next(x for x in range(i+1,len(C)) if C[x])
            if bal(c)==0: rm([(i,i)])
            if bal(C[k])==0: rm([(k,k)],[(i,L[i].rstrip()[:-2].rstrip())] if L[i].rstrip().endswith(m[1]) else ())
        if re.search(r'[^,]$',c) and i and C[i-1].endswith(',') and L[i-1].rstrip().endswith(',') and bal(c)==0: rm([(i,i)],[(i-1,L[i-1].rstrip()[:-1])])
    return out
def words_dead():
    "remove top-level chunks whose name is unused elsewhere"
    global S
    total=0
    while True:
        cl={f:clean(L) for f,L in S.items()};ch=[]
        for f,C in cl.items():
            i=0
            while i<len(C):
                if not C[i]: i+=1;continue
                j=stmt(C,i)
                if j is None: i+=1;continue
                t=' '.join(C[i:j+1])
                m=re.match(r'#\s*define\s+(\w+)',t) or re.match(r'(?!typedef|#|extern|struct \w+ \{|enum)[\w \*]*?\b(\w+)\s*\(',t)
                ch.append((f,i,j,m and m[1],set(re.findall(r'\w+',t))));i=j+1
        from collections import Counter
        c=Counter(w for x in ch for w in x[4]);own=Counter(x[3] for x in ch if x[3])
        dead=[x for x in ch if x[3] and c[x[3]]<=own[x[3]] and x[3]!='main' and not (x[1]==0 and x[3].endswith('_H_'))]
        if not dead: return
        new={f:list(L) for f,L in S.items()}
        for f,i,j,nm,_ in dead:
            for k in range(i,j+1): new[f][k]=None
            k=i-1
            while k>=0 and not cl[f][k] and (new[f][k] is None or new[f][k].strip()[:1] in '/*'): new[f][k]=None;k-=1
        if not test(0,new): print('dead failed',[x[3] for x in dead][:40]);S_=new;return
        S=new;print('dead',len(dead),cnt(),flush=True)
LIM=60
def save():
    for f,L in S.items(): 
        p=f'{W}/{f}'
        if os.path.exists(p) or any(clean(L)): open(p,'w').write(text(L))
def full():
    "check everything; on failure roll back the edit to blame"
    global S
    while True:
        with lock: st=S;h=list(hist)
        if not build(5,st,'-O1'): print('O1 build fails');return
        rs=[None]*4
        def one(k): rs[k]=run(5,f'B{k}',60)
        T=[threading.Thread(target=one,args=(k,)) for k in range(4)];[t.start() for t in T];[t.join() for t in T]
        bad=[k for k in range(4) if rs[k].returncode]
        if not bad: globals()['GOOD']=(st,len(h));return
        k=bad[0]
        m=re.match(rb'(\d+) ',rs[k].stdout)
        print('FULL FAIL',rs[k].returncode,rs[k].stdout[:150],flush=True)
        if m: idx=[B[k][int(m[1])]]
        else: idx=B[k]
        wl(idx,'one')
        good,gn=GOOD;lo,hi=gn,len(h)  # state good+h[gn:lo] ok
        def at(n):
            s=good
            for e in h[gn:n]: s=apply(s,e)
            return s
        while hi-lo>1:
            mid=(lo+hi)//2
            if build(6,at(mid)) and run(6,'one',5 if m else 60).returncode==0: lo=mid
            else: hi=mid
        ed=h[hi-1];print('blame',[(f,i,o) for (f,i),(o,nw) in ed.items()][:6],flush=True)
        with lock:
            new={f:list(L) for f,L in S.items()}
            for (f,i),(o,nw) in ed.items(): new[f][i]=o
            if m: A.insert(0,idx[0]);wl(A,'A')
            if test(7,new): S=new;hist.append({x:(b,a) for x,(a,b) in ed.items()});tabu.add(frozenset(ed))
            else: S=at(lo);del hist[lo:];print('rolled back to',lo,'of',len(h))
def para(items,fn):
    it=iter(items);l2=threading.Lock()
    def w(d):
        while time.time()<END:
            with l2: x=next(it,None)
            if x is None: return
            fn(d,x)
    T=[threading.Thread(target=w,args=(d,)) for d in range(4)];[t.start() for t in T];[t.join() for t in T]
tabu=set()
def sweep(minsz,mode='x',maxsz=10**9):
    c=[x for f in files for x in gen(f,mode)];seen=set();q=[]
    for s,e in c:
        k=frozenset(e.items())
        if k in seen or frozenset(e) in tabu or not minsz<=s<=maxsz or not e: continue
        seen.add(k);q.append((s,e))
    if mode!='brace': q.sort(key=lambda x:-x[0])
    b=cnt();t=time.time();n=[0,0]
    key=lambda e:frozenset((f,S[f][i],e[(f,i)][1]) for f,i in e)
    def fn(d,x):
        k=(frozenset(x[1].items()))
        if failed.get(k,-99)>=len(hist)-40: return
        n[1]+=1
        if attempt(d,x[1]): n[0]+=1
        else: failed[k]=len(hist)
        if d==0 and time.time()-last[0]>50: pass
    para(q,fn);print(f'sweep {minsz} {mode}: {len(q)} cands, {n} {b}->{cnt()} {time.time()-t:.0f}s, left {END-time.time():.0f}',flush=True)
failed={};last=[time.time()]
def brace():
    def grp(d,es):
        if not es: return
        ed={}
        for e in es:
            for k,v in e.items():
                if k in ed:
                    o,nw=ed[k]
                    if nw is None or v[1] is None: break   # conflict, later sweep
                    t=nw
                    if v[1].rstrip()==v[0].rstrip()[:-1].rstrip(): t=nw.rstrip()[:-1].rstrip()
                    else: t=nw.replace('}','',1)
                    ed[k]=(o,t)
                else: ed[k]=v
        if attempt(d,ed) or len(es)==1: return
        m=len(es)//2;grp(d,es[:m]);grp(d,es[m:])
    b=cnt();para([[e for s,e in gen(f,'brace')] for f in files],grp);print('brace',b,cnt(),flush=True)
def commit(msg):
    save();r=subprocess.run(f'cd {W} && git add -u && python3 {H}/check.py --clean && python3 {H}/valid.py && git commit -qm "{msg}" && echo committed',shell=True,capture_output=True,text=True);print(r.stdout[-400:],flush=True)
def coverage():
    import json,gzip,glob
    build(8,S);D=f'{H}/w/8'
    [os.remove(x) for x in glob.glob(D+'/*.gc*')]
    r=subprocess.run(f"gcc -O0 -w --coverage -fprofile-update=single -Dmain=tp_main -Ilib/include tree_print.c lib/src/lib.c {H}/o/hcov.o {H}/o/[cps].o -o t",shell=True,cwd=D,capture_output=True,text=True);print(r.stderr[:300])
    T=[threading.Thread(target=run,args=(8,f'B{k}',100)) for k in range(4)];[t.start() for t in T];[t.join() for t in T]
    r=subprocess.run("gcov -t --json-format *.gcda",shell=True,cwd=D,capture_output=True,text=True)
    cov={}
    for l in r.stdout.splitlines():
        for f in json.loads(l)['files']:
            p=os.path.normpath(f['file'])
            for x in f['lines']: k=(p,x['line_number']);cov[k]=cov.get(k,0)+x['count']
    C={}
    for f,L in S.items():
        n=0
        for i,l in enumerate(L):
            if l is not None:
                n+=1
                if (f,n) in cov: C[(f,i)]=cov[(f,n)]
    print('cov lines',len(C),'zero',sum(1 for v in C.values() if not v),flush=True)
    c=sorted(((s,e) for f in files for s,e in gen(f,'x')),key=lambda x:-x[0]);used=set();pick=[]
    for s,e in c:
        ks=sorted(e)
        if any(k in used for k in ks): continue
        code=[k for k in ks if e[k][1] is None and k in C]
        hdr=[k for k in ks if e[k][1] is None and S[k[0]][k[1]].strip()[:1] not in '/*']
        if re.match(r'\s*(\} *else *)?(if|for|while) ?\(',S[hdr[0][0]][hdr[0][1]]) if hdr else False:
            for n,k in enumerate(hdr):
                if S[k[0]][k[1]].rstrip().endswith('{') or n==0 and S[k[0]][k[1]].rstrip().endswith(';'): break
            if n==0 and S[k[0]][k[1]].rstrip().endswith(';'): continue
            code=[k for k in code if k not in hdr[:n+1]]
        if code and not any(C[k] for k in code):
            pick.append(e);used.update(ks)
    print('picked',len(pick),sum(map(len,pick)));b=cnt()
    pick.sort(key=lambda e:min(e))
    def grp(d,es):
        if not es or time.time()>END: return
        ed={}
        for e in es: ed.update(e)
        if attempt(d,ed) or len(es)==1: return
        m=len(es)//2;grp(d,es[:m]);grp(d,es[m:])
    m=max(1,len(pick)//12)
    para([pick[i:i+m] for i in range(0,len(pick),m)],grp);print('coverage',b,cnt(),END-time.time(),flush=True)
if __name__=='__main__':
    print('start',cnt(),len(A));t=time.time()
    assert build(0,S);print('build',time.time()-t);r=run(0,'A',60);print('run',r.returncode,r.stdout,time.time()-t,flush=True)
    LIM=8
    words_dead();GOOD=(S,0);coverage();words_dead();hist.clear();GOOD=(S,0);full();commit('Remove unused code')
    for sizes in ((12,),'b',(4,),(2,),'b',(1,),'b',(1,),'b'):
        if time.time()>END: break
        if sizes=='b': brace()
        else: sweep(sizes[0])
        full();commit('Reduce')
