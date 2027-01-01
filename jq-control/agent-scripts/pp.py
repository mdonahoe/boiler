import re,subprocess,sys
f=sys.argv[1]; fl="-D_GNU_SOURCE -DIEEE_8087=1 -DUSE_DECNUM=1 -DHAVE_MEMMEM=1 -DHAVE_ALLOCA_H=1 -DHAVE_PTHREAD=1 -DHAVE_PTHREAD_KEY_CREATE=1 -DHAVE_PTHREAD_ONCE=1 -DHAVE_ATEXIT=1 -DDECLITEND=1 -I. -Isrc -Ivendor -Ivendor/decNumber".split()+sys.argv[2:]
s=open(f,encoding='latin-1').read()
s=re.sub(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|//[^\n]*|/\*.*?\*/',lambda m: m[0] if m[0][0]!='/' else ' '+'\n'*m[0].count('\n'),s,flags=re.S)
L=s.split('\n'); out=[]; cont=False
for i,l in enumerate(L):
    if l.strip() and not cont: out.append(f'__MK{i}__')
    out.append(l); prev=cont; cont=l.endswith('\\')
import os
t=os.path.join(os.path.dirname(f),'zz_tmp.c'); open(t,'w',encoding='latin-1').write('\n'.join(out))
r=subprocess.run(['gcc','-E','-P',*fl,t],capture_output=True,text=True,errors='replace'); os.remove(t)
print(r.stderr[:300])
keep={int(x) for x in re.findall(r'__MK(\d+)__',r.stdout)}
res=[];k=False;cont=False
for i,l in enumerate(L):
    if not cont: k=i in keep and not re.match(r'\s*#\s*(if|el|endif|undef|error)',l)
    if k and l.strip(): res.append(l.rstrip())
    cont=l.endswith('\\')
open(f,'w',encoding='latin-1').write('\n'.join(res)+'\n'); print(f,len(L),len(res))
