import sys,os,subprocess,threading,time,re,glob,shutil,collections
W='/tmp/claude-0/s/458575124780/scratchpad/k/tree-sitter-advice/workspace/'; K=os.path.dirname(os.path.abspath(__file__))+'/'
sys.path.insert(0,K+'..')
import size
mode=sys.argv[1]; budget=float(sys.argv[2]); T0=time.time()
files=[f for f in subprocess.run(['git','ls-files'],cwd=W,capture_output=True,text=True).stdout.split() if f.endswith(('.c','.h')) and not f.startswith('grammars') and os.path.exists(W+f)]
base={f:open(W+f,'rb').read() for f in files}
dead={f:bytearray(len(base[f])) for f in files}
WARN=['-Werror=implicit-function-declaration','-Werror=int-conversion','-Werror=incompatible-pointer-types','-Werror=implicit-int','-Wno-error=uninitialized']
def dirfor(k):
    d=K+'t%s_%s/'%(mode,k); shutil.rmtree(d,1)
    for f in files: os.makedirs(os.path.dirname(d+f),exist_ok=True); open(d+f,'wb').write(base[f])
    return d
def render(f,dd):
    b=base[f]
    if not any(dd): return b
    return bytes(c for c,x in zip(b,dd) if not x)
INC=['-Ilib/src','-Ilib/include']
def build(d,out='p',opt=['-O0','-ftrivial-auto-var-init=pattern'],link=True):
    r=subprocess.run(['gcc',*WARN,*INC,'-fsyntax-only','lib/src/lib.c','tree_print.c'],cwd=d,capture_output=True)
    if r.returncode: return r.stderr
    r=subprocess.run(['gcc',*WARN,*opt,*INC,'lib/src/lib.c','tree_print.c',K+'gc.o',K+'gp.o',K+'gs.o','-o',out],cwd=d,capture_output=True)
    return r.stderr if r.returncode else None
def runs(d,which='fast.bin'): return subprocess.run([K+'runner',d+'p',K+which],stdout=-3).returncode==0
lock=threading.Lock(); ver=0; stats=collections.Counter(); saved=0
cur={}  # d-> rendered cache
log=[]
def test(d,snap,items,which='fast.bin'):
    dd={f:bytearray(snap[f]) for f in {i[0] for i in items}}
    for f,rs in items:
        for s,e in rs: dd[f][s:e]=b'\1'*(e-s)
    for f in files:
        x=dd.get(f) or snap[f]; key=bytes(x)
        if cur.get((d,f))!=key: open(d+f,'wb').write(render(f,x)); cur[(d,f)]=key
    stats['t']+=1
    if build(d): return False
    stats['b']+=1
    return runs(d,which)
def nodes(f):
    r=subprocess.run([K+'dump',W+f],capture_output=True,text=True).stdout.splitlines()
    N=[]
    for l in r:
        s,e,p,n,fl,t=l.split(' ',5); N.append([int(s),int(e),int(p),n=='1',fl,t,[]])
    for i,x in enumerate(N):
        if x[2]>=0: N[x[2]][6].append(i)
    return N
def gain(f,rs):
    b=base[f]; lo=b.rfind(b'\n',0,rs[0][0])+1; hi=b.find(b'\n',rs[-1][1]); hi=len(b) if hi<0 else hi
    m=bytearray(hi-lo)
    for s,e in rs: m[s-lo:e-lo]=b'\1'*(e-s)
    def cnt(t): 
        return sum(1 for l in size.C_COMMENTS.sub(lambda m:'' if m.group(0)[0]=='/' else m.group(0),t.decode('latin-1')).split('\n') if l.strip())
    return cnt(b[lo:hi])-cnt(bytes(c if (not x or c==10) else 32 for c,x in zip(b[lo:hi],m)))
DEL=re.compile(r'(_statement|declaration|_definition|preproc_\w+|enumerator|initializer_pair|comment)$')
def items(f,cov=None):
    N=nodes(f); b=base[f]; out={}
    def add(*rs):
        rs=tuple((s,e) for s,e in rs if e>s)
        if rs and rs not in out:
            g=gain(f,rs)
            if g>0: out[rs]=g
    def nl(s,e):  # extend with separators
        m=re.compile(rb'\s*,').match(b,e)
        return (s,m.end() if m else e)
    for i,x in enumerate(N):
        s,e,p,nm,fl,t,ch=x
        if not nm or p<0: continue
        pt=N[p][5]
        if cov is not None:
            l0=b.count(b'\n',0,s)+1; l1=l0+b.count(b'\n',s,e); c=[cov[l] for l in range(l0,l1+1) if l in cov]
            if not(c and not any(c)): continue
            if t in('function_definition','case_statement') or (t.endswith('_statement') and pt in('compound_statement','case_statement')) or t=='else_clause' : add((s,e))
            elif t=='declaration' and pt in('compound_statement',): add((s,e))
            continue
        if t in('compound_statement',) and pt!='function_definition' : add((s,s+1),(e-1,e))
        if (DEL.search(t) or t in('else_clause','initializer_list','parameter_declaration','declaration_list')) and t not in('comment','compound_statement','preproc_arg','preproc_params','preproc_directive'):
            if b[s:e].endswith(b'\n'): add((s,e-1))
            else: add(nl(s,e))
        elif pt in('initializer_list','argument_list') : add(nl(s,e))
        if t in('if_statement','while_statement','for_statement','do_statement','else_clause','switch_statement','case_statement','labeled_statement'):
            for c in ch:
                y=N[c]
                if y[5]=='compound_statement': add((s,y[0]+1),(y[1]-1,e)); add((s,y[0]),(y[1],e))
                elif y[3] and (y[5].endswith('_statement') or y[5]=='else_clause'):
                    add((s,y[0]),(y[1],e))
                    if y[5]=='else_clause':
                        z=N[y[6][-1]]; add((s,z[0]),(z[1],e))
                        if z[5]=='compound_statement': add((s,z[0]+1),(z[1]-1,e))
        if t in('binary_expression','conditional_expression','comma_expression'):
            for c in ch:
                y=N[c]
                if y[3]: add((s,y[0]),(y[1],e))
        if t.startswith('preproc_if') or t.startswith('preproc_el'):
            txt=b[s:e]; l1=txt.find(b'\n'); 
            alt=[c for c in ch if N[c][4]=='alternative']
            if t.startswith('preproc_if'):
                if alt:
                    a=N[alt[0]]; add((s,s+l1),(a[0],e))
                    al=b.find(b'\n',a[0]); add((s,al),(b.rfind(b'#',s,e),e))
                else:
                    add((s,s+l1),(b.rfind(b'#',s,e),e))
                    m=re.compile(rb'#if.*\n#define.*\n').match(txt)
                    if m: add((s,s+m.end()-1),(b.rfind(b'#',s,e),e))
        if t in('preproc_function_def','preproc_def') and b'\\\n' in b[s:e]:
            q=b.find(b'\n',s)+1
            while q<e:
                z=b.find(b'\n',q)+1 or len(b)
                add((q,z)); q=z
    return [(g,f,rs) for rs,g in out.items()]
def covdata():
    d=dirfor('cov'); 
    er=build(d,opt=['-O0','--coverage'],out='p')
    if er: sys.exit(er.decode())
    print('cov base ok',runs(d),runs(d,'slow.bin'))
    subprocess.run('gcov -r *.gcda >/dev/null 2>&1; gcov *.gcda >/dev/null 2>&1',shell=True,cwd=d)
    R=collections.defaultdict(dict)
    for g in glob.glob(d+'*.gcov'):
        name=None
        for l in open(g,errors='replace'):
            a=l.split(':',2)
            if len(a)<3: continue
            if a[1].strip()=='0':
                if a[2].startswith('Source:'): name=os.path.normpath(a[2][7:].strip())
            elif a[0].strip()!='-' and name in base:
                n=int(a[1]); c=0 if a[0].strip()[0] in '#=' else 1
                R[name][n]=R[name].get(n,0) or c
    return R
its=[]
only=sys.argv[3].split(',') if len(sys.argv)>3 else None
if mode=='cov':
    R=covdata()
    for f in files: its+=items(f,R[f])
else:
    for f in files:
        if not only or any(o in f for o in only): its+=items(f)
# queue
if mode=='cov':
    # maximal only first, as chunks per file
    its.sort(key=lambda x:-x[0]); Q=[]
    byf=collections.defaultdict(list)
    for g,f,rs in its: byf[f].append((g,f,rs))
    Q=[[x for x in its]]+[]
else:
    its.sort(key=lambda x:-x[0]); Q=[]
    i=0
    while i<len(its):
        g=its[i][0]; k=1 if g>=3 else 2 if g==2 else 4
        Q.append(its[i:i+k]); i+=k
    def hot(x):
        t=base[x[1]][x[2][0][0]:x[2][-1][1]]
        return len(x[2])==1 and (re.search(rb'^(else\s*)?(if|while|for)?[^{}]*\{\s*\}$',t) and t[:4] in(b'if (',b'else') or re.match(rb'(LOG|ts_assert|#ifdef DEBUG|#if|#define|[\w]*array_delete|ts_free|ts_\w+_delete|ts_\w+_release|static_assert)',t))
    H=[x for x in its if hot(x)]; byf=collections.defaultdict(list)
    for x in H: byf[x[1]].append(x)
    HQ=[]
    for f,l in byf.items():
        l.sort(key=lambda x:x[2][0][0]); HQ+=[l[i:i+10] for i in range(0,len(l),10)]
    Q=HQ+[q for q in Q if q[0][0]<60 and not hot(q[0]) and ('unicode/' not in q[0][1])]; print(len(HQ),'hot')
print(len(its),'items',len(Q),'tasks'); sys.stdout.flush()
import heapq
heap=[(0 if mode=='cov' else n,n,q) for n,q in enumerate(Q)]; heapq.heapify(heap); cnt=len(heap); busy=0
def isdead(x):
    return all(all(dead[x[1]][s:e]) for s,e in x[2])
def worker(k):
    global ver,cnt,busy
    d=dirfor(k)
    while time.time()-T0<budget:
        with lock:
            if not heap:
                if not busy: return
                t=None
            else:
                pr,_,t=heapq.heappop(heap); t=[x for x in t if not isdead(x)]; busy+=1
                v=ver; snap={f:bytes(dead[f]) for f in files}
        if t is None: time.sleep(.1); continue
        try:
            if not t: continue
            ok=test(d,snap,[(f,rs) for g,f,rs in t])
            while ok:
                with lock:
                    if ver==v or stats['final']:
                        for g,f,rs in t:
                            for s,e in rs: dead[f][s:e]=b'\1'*(e-s)
                        ver+=1; log.append([x[1:] for x in t]); stats['ok']+=1; stats['g']+=sum(x[0] for x in t); break
                    v=ver; snap={f:bytes(dead[f]) for f in files}
                stats['re']+=1
                ok=test(d,snap,[(f,rs) for g,f,rs in t],'mini.bin')
            else:
                if len(t)>1:
                    with lock:
                        n=4 if mode=='cov' and len(t)>8 else 2; st=-(-len(t)//n)
                        for a in range(0,len(t),st): cnt+=1; heapq.heappush(heap,(pr if mode!='cov' else -len(t[a:a+st]),cnt,t[a:a+st]))
        finally:
            with lock: busy-=1
def main():
    d=dirfor('base'); er=build(d)
    if er or not all([p.wait()==0 for p in [subprocess.Popen([K+'runner',d+'p',K+'full%d.bin'%i],stdout=-3) for i in range(4)]]): print('BASE FAILS',er); return
    th=[threading.Thread(target=worker,args=(k,)) for k in range(4)]
    [t.start() for t in th]; [t.join() for t in th]
    def full(n,commit=False):
        zero={f:bytes(len(base[f])) for f in files}
        L=[i for t in log[:n] for i in t]
        for f in files: dead[f][:]=zero[f]
        for f,rs in L:
            for s,e in rs: dead[f][s:e]=b'\1'*(e-s)
        for f in files: open(d+f,'wb').write(render(f,dead[f]))
        if build(d): return False
        P=[subprocess.Popen([K+'runner',d+'p',K+'full%d.bin'%i],stdout=-3) for i in range(4)]
        return all([p.wait()==0 for p in P])
    while log and not full(len(log)):
        lo,hi=0,len(log)
        while hi-lo>1:
            m=(lo+hi)//2
            if full(m): lo=m
            else: hi=m
        print('BAD',log[hi-1],[base[f][rs[0][0]:rs[0][0]+80] for f,rs in log[hi-1]]); del log[hi-1]
    for f in files:
        o=render(f,dead[f])
        if o!=base[f]:
            # drop blank lines caused by edits
            o=b'\n'.join(l.rstrip() for l in o.split(b'\n')); o=re.sub(rb'\n\n+',b'\n\n',o)
            open(W+f,'wb').write(o)
    print(dict(stats),'left',len(heap),round(time.time()-T0))
main()
