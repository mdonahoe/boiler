# resolve conditionals. run in workspace: cond.py cfiles...
import sys,re,subprocess,os,shutil,concurrent.futures as cf
sys.path.insert(0,os.path.dirname(__file__));from clib import *
T='/tmp/claude-0/s/458575124780/scratchpad/k/git-control/tools/mark'
FL=open(os.path.dirname(os.path.abspath(__file__))+'/flags').read().strip()
files=[f for f in subprocess.check_output(['git','ls-files'],text=True).split('\n') if f.endswith(('.c','.h')) and os.path.exists(f)]
shutil.rmtree(T,ignore_errors=True)
info={}
for n,f in enumerate(files):
    s=open(f,encoding='latin-1').read();out=[];p=0;c=0;st=[];groups=[]
    for k,x,a,b in [t for t in lex(s) if t[0]=='dir']:
        g=re.match(r'\s*#\s*(ifdef|ifndef|if|elif|else|endif)\b',x)
        if not g: continue
        d=g.group(1)
        if d.startswith('if'): st.append([(d,a,b,c)]);groups.append(st[-1])
        else: 
            if d=='endif' and not any(y[0]=='else' for y in st[-1]):
                out.append(s[p:a]+f'#else\n__MARK_{n}_{c}E__\n');p=a
            st[-1].append((d,a,b,c))
            if d=='endif': st.pop()
        out.append(s[p:b]+f'\n__MARK_{n}_{c}__\n' if d!='endif' else s[p:b]);p=b;c+=1
    out.append(s[p:]);os.makedirs(os.path.dirname(f'{T}/{f}'),exist_ok=True)
    open(f'{T}/{f}','w',encoding='latin-1').write(''.join(out));info[f]=(n,s,groups)
if os.path.exists('version-def.h'): shutil.copy('version-def.h',T)
for x in ('command-list.h','config-list.h','hook-list.h'):
    if os.path.exists(x): shutil.copy(x,T)
def pp(f):
    r=subprocess.run(f'cc {FL} -E -P {f}',shell=True,cwd=T,capture_output=True,text=True,errors='replace')
    if r.returncode: print(f,r.stderr[:300])
    return set(re.findall(r'__MARK_(\w+?)__',r.stdout))
seen=set()
with cf.ThreadPoolExecutor(4) as ex:
    for r in ex.map(pp,sys.argv[1:]): seen|=r
for f,(n,s,groups) in info.items():
    cuts=[]
    for g in groups:
        br=[x for x in g if x[0]!='endif'];e=g[-1]
        act=[f'{n}_{x[3]}' in seen for x in br]
        none=f'{n}_{e[3]}E' in seen
        tot=sum(act)+none
        if tot==0: continue
        if tot==1:
            for i,x in enumerate(br):
                nx=g[i+1]
                if act[i]: cuts.append((x[1],x[2]))
                else: cuts.append((x[1],nx[1]))
            cuts.append((e[1],e[2]))
    if cuts: open(f,'w',encoding='latin-1').write(cut(s,cuts))
