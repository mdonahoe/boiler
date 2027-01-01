# resolve #if groups in cwd tree; uses gcc -E with markers
import re,os,sys,subprocess,glob,shutil,collections
srcs=open('../srcs').read().split()
files=[f for f in glob.glob('**/*',recursive=True) if f.endswith(('.c','.h','.def','.y')) and os.path.isfile(f)]
tmp='../wm'; shutil.rmtree(tmp,ignore_errors=True); shutil.copytree('.',tmp,ignore=shutil.ignore_patterns('.git','*.o','.o'))
D=re.compile(r'\s*#\s*(if|ifdef|ifndef|elif|else|endif)\b')
info={}; n=0
gen={s for s in srcs if s.startswith('builtins/') and os.path.exists(s[:-1]+'def')}|{'y.tab.c','syntax.c','y.tab.h','mksyntax.c','support/mksignames.c','builtins/mkbuiltins.c','builtins/psize.c'}
for f in files:
    if f in gen or 'builtins/builtins.c'==f or 'builtext' in f: continue
    L=open(f,encoding='latin-1').read().split('\n')
    out=[];stack=[];groups=[];i=0;incom=False
    while i<len(L):
        m=None if incom else D.match(L[i]); j=i
        if m:
            while L[j].endswith('\\'): j+=1
            # comment running over
            t='\n'.join(L[i:j+1])
            while t.rfind('/*')>t.rfind('*/'): j+=1;t+='\n'+L[j]
            k=m.group(1)
            if k.startswith('if'):
                n+=1; g={'pre':n,'b':[]}; out.append('@@%d@@'%n); stack.append(g); groups.append(g)
            g=stack[-1]
            out+=L[i:j+1]
            if k=='endif': g['end']=(i,j); stack.pop()
            else: n+=1; g['b'].append((i,j,n)); out.append('@@%d@@'%n)
            i=j+1; continue
        t=L[i]
        if incom:
            if '*/' in t: incom=t.rfind('/*')>t.rfind('*/')
        else:
            s=re.sub(r'"(\\.|[^"\\])*"','',t)
            if s.rfind('/*')>s.rfind('*/'): incom=True
        out.append(t); i+=1
    assert not stack,f
    info[f]=(L,groups)
    open(os.path.join(tmp,f),'w',encoding='latin-1').write('\n'.join(out))
CF='-DPROGRAM="bash" -DCONF_HOSTTYPE="x86_64" -DCONF_OSTYPE="linux-gnu" -DCONF_MACHTYPE="x86_64-pc-linux-gnu" -DCONF_VENDOR="pc" -DLOCALEDIR="/usr/local/share/locale" -DPACKAGE="bash" -DSHELL -DHAVE_CONFIG_H -I. -Iinclude -Ilib -Ibuiltins -Ilib/sh -Ilib/glob'.split()
cnt=collections.Counter()
for d in glob.glob('builtins/*.def'): # pass markers through mkbuiltins
    subprocess.run(['./mkbuiltins','-D','.',os.path.basename(d)],cwd=tmp+'/builtins')
ps=[]
for s in srcs+['y_raw']:
    if s=='y.tab.c': continue
    a=[s]
    if s=='y_raw':
        # C parts of parse.y: strip grammar specifics
        t=open(tmp+'/parse.y',encoding='latin-1').read()
        p=re.split(r'(?m)^%%.*$',t); p[1]=re.sub(r'(?m)^@@\d+@@$','',p[1])
        open(tmp+'/parse.y','w',encoding='latin-1').write('%%'.join(p))
        q=subprocess.run(['yacc','-o','y_raw.c','parse.y'],cwd=tmp,capture_output=True)
        if q.returncode: print(q.stderr[-500:])
        a=['y_raw.c']
    ps.append(subprocess.Popen(['gcc','-E','-P','-w']+CF+a,cwd=tmp,stdout=subprocess.PIPE,stderr=subprocess.PIPE))
    if len(ps)==5:
        for p in ps:
            o,e=p.communicate(); cnt.update(map(int,re.findall(rb'@@(\d+)@@',o)))
            if p.returncode: print(p.args[-1],e[:300])
        ps=[]
for p in ps:
    o,e=p.communicate(); cnt.update(map(int,re.findall(rb'@@(\d+)@@',o)))
    if p.returncode: print(p.args[-1],e[:300])
for f,(L,groups) in info.items():
    dead=set(); ch=False
    for g in groups:
        pre=cnt[g['pre']]
        b=g['b']; e=g['end']
        live=[x for x in b if cnt[x[2]]]
        if pre==0: continue
        ends=[x[0] for x in b[1:]]+[e[0]]
        for x,en in zip(b,ends):
            if not cnt[x[2]] : dead.update(range(x[1]+1,en))
        full=[x for x in live if cnt[x[2]]==pre]
        if not live: dead.update(range(b[0][0],e[1]+1))
        elif len(full)==1 and len(live)==1:
            for x in b: dead.update(range(x[0],x[1]+1))
            dead.update(range(e[0],e[1]+1))
        else:
            # drop dead else/elif directive lines when last
            k=len(b)-1
            while k>0 and not cnt[b[k][2]]: dead.update(range(b[k][0],b[k][1]+1)); k-=1
    if dead: open(f,'w',encoding='latin-1').write('\n'.join(l for i,l in enumerate(L) if i not in dead))
