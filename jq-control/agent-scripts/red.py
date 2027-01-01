# parallel line-block deletion reducer: 4 workers, each owns a set of files
import sys,os,subprocess,shutil,time,json,glob,resource
T=os.path.dirname(os.path.abspath(__file__)); W=sys.argv[1]; files=sys.argv[3:]; end=time.time()+float(sys.argv[2])
sys.path.insert(0,T); import check,cases
from time_left import describe
D=os.path.join(T,'red_'+files[0].replace('/','_')); shutil.rmtree(D,ignore_errors=True); shutil.copytree(W,D,ignore=shutil.ignore_patterns('.git'))
inc=['-D_GNU_SOURCE','-DIEEE_8087=1','-DUSE_DECNUM=1','-I.','-Isrc','-Ivendor','-Ivendor/decNumber','-w']
srcs=glob.glob('src/*.c',root_dir=D)+glob.glob('vendor/decNumber/*.c',root_dir=D)
def cc(f): return subprocess.run(['gcc',*inc,'-c',f,'-o',f[:-2]+'.o'],cwd=D,stderr=subprocess.DEVNULL).returncode==0
for f in srcs: assert cc(f)
E=[(n,json.load(open(f'{T}/expected/{n}.json'))) for n in sorted(os.listdir(T+'/cases'))]
last=[]
if 'dtoa' in files[0]: E=[x for x in E if 'e+308' in x[1][1]][:12]
else:
    import random; R=random.Random; X=T+'/extra'
    extra=sorted(os.listdir(X)); E=E+[(('../extra/'+n),json.load(open(T+'/extraexp/'+n+'.json'))) for n in extra]
def lim(): check.limit()
def one(n,e):
    with open(f'{T}/cases/{n}/input','rb') as i:
        try: r=subprocess.run([D+'/jq','.'],stdin=i,capture_output=True,timeout=2,preexec_fn=None)
        except subprocess.TimeoutExpired: return False
    return [r.returncode,r.stdout.decode('latin-1'),r.stderr.decode('latin-1')]==e
def ok(f):
    hs=[f] if f.endswith('.c') else srcs
    if not all(cc(h) for h in hs): 
        return False
    if subprocess.run(['gcc','-o','jq',*[s[:-2]+'.o' for s in srcs]],cwd=D,stderr=subprocess.DEVNULL).returncode: return False
    for x in list(last):
        if not one(*x): return False
    for x in E:
        if not one(*x):
            if x in last: last.remove(x)
            last.insert(0,x); del last[12:]; return False
    return True
resource.setrlimit(resource.RLIMIT_AS,(4<<30,4<<30)); resource.setrlimit(resource.RLIMIT_CORE,(0,0)); resource.setrlimit(resource.RLIMIT_FSIZE,(10**8,10**8))
for f in files:
    p=D+'/'+f; L=open(p,encoding='latin-1').read().split('\n'); L=[l for l in L if l.strip()]; n0=len(L)
    wr=lambda X: open(p,'w',encoding='latin-1').write('\n'.join(X)+'\n')
    sz=max(len(L)//8,1)
    while time.time()<end:
        i=len(L)
        ch=False
        while i>0 and time.time()<end:
            a=max(0,i-sz); C=L[:a]+L[i:]
            t=''.join(L[a:i]); bal=t.count('{')==t.count('}')
            if bal or sz>8 or 1:
                wr(C) 
                if (bal and ok(f)): L=C; ch=True
            i=a
        if sz==1:
            if not ch: break
        else: sz=max(1,sz//2)
    wr(L)
    if f.endswith('.h'): [cc(h) for h in srcs]
    else: cc(f)
    shutil.copy(p,T+'/out_'+f.replace('/','__')); print(f,n0,len(L),flush=True)
