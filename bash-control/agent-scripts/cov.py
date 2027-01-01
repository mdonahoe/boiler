# coverage prune in cwd. arg: none. uses ../cov.json {file:{line:count}}
import re,sys,json,os,subprocess,glob
cov=json.load(open('../cov.json'))
TOK=re.compile(r'''//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])+'|\n[ \t]*\#(?:\\\n|/\*.*?\*/|[^\n])*|[A-Za-z_]\w*|\s+|.''',re.S)
def toks(s,base):
    r=[];p=0
    for m in TOK.finditer(s):
        t=m.group(0)
        if t.isspace() or t.startswith(('//','/*')) : continue
        if t[0]=='\n': r.append(('#',base+m.start(),base+m.end())); continue
        r.append((t,base+m.start(),base+m.end()))
    return r
class P:
    def __init__(s,T,lineof,lc): s.T=T;s.i=0;s.lineof=lineof;s.lc=lc;s.ed=[]
    def pk(s,k=0): return s.T[s.i+k][0] if s.i+k<len(s.T) else None
    def par(s):
        assert s.pk()=='('; d=0
        while 1:
            t=s.pk()
            if t is None: raise ValueError
            if t=='(': d+=1
            if t==')': d-=1
            s.i+=1
            if d==0: return
    def dead(s,a,b): # token idx range [a,b)
        l=range(s.lineof(s.T[a][1]),s.lineof(s.T[b-1][1])+1)
        c=[s.lc[x] for x in l if x in s.lc]
        return bool(c) and not any(c)
    def rm(s,a,b,rep=''): s.ed.append((s.T[a][1],s.T[b-1][2],rep))
    # parse statement; returns node (kind,a,b,...)
    def st(s):
        a=s.i;t=s.pk()
        if t is None: raise ValueError
        if t=='#': s.i+=1; return ('pp',a,s.i)
        if t=='{': 
            s.i+=1;k=[]
            while s.pk()!='}': k.append(s.st())
            s.i+=1; return ('{',a,s.i,k)
        if t=='if':
            s.i+=1;s.par();c=s.i;x=s.st();e=None;ei=None
            if s.pk()=='else': ei=s.i;s.i+=1;e=s.st()
            return ('if',a,s.i,c,x,ei,e)
        if t in('while','for','switch'):
            s.i+=1;s.par();x=s.st();return (t,a,s.i,x)
        if t=='do':
            s.i+=1;x=s.st();s.i+=1;s.par();assert s.pk()==';';s.i+=1;return('do',a,s.i,x)
        if t in('case','default'):
            d=0
            while s.pk()!=':' : s.i+=1
            s.i+=1; return ('case',a,s.i)
        if re.match(r'[A-Za-z_]',t) and s.pk(1)==':' : s.i+=2; return ('label',a,s.i,t)
        d=0
        while 1:
            t=s.pk()
            if t is None or (t=='}' and d==0): raise ValueError
            if t in '([{' : d+=1
            if t in ')]}': d-=1
            s.i+=1
            if t==';' and d==0: break
        return ('s',a,s.i)
    def haslab(s,a,b): 
        # labels / case inside
        for i in range(a,b):
            if s.T[i][0] in('case','default','#'): return True
            if s.T[i][0]==':' and i>0 and re.match(r'[A-Za-z_]\w*$',s.T[i-1][0]) and s.T[i-2][0] in(';','{','}',')',':'): return True
        return False
    def pure(s,a,b):
        x=[t[0] for t in s.T[a:b]]
        for i,t in enumerate(x):
            if t=='=' and x[i-1] not in('=','!','<','>') and x[i+1]!='=': return False
            if t in '+-' and i+1<len(x) and x[i+1]==t: return False
            if t=='(' and i and re.match(r'[a-z_]\w*$',x[i-1]) and x[i-1] not in('sizeof','defined','strcmp','strlen','strchr','STREQ','strncmp','isalpha','legal_identifier','legal_number','member','if'): return False
        return True
    def vis(s,n,inseq):
        k=n[0];a,b=n[1],n[2]
        if k in('pp','case','label'): return
        if inseq and not s.haslab(a,b) and s.dead(a,b) and not(k=='s' and s.isdecl(a)): s.rm(a,b); return
        if k=='{':
            K=n[3]
            # switch sections
            s.seq(K)
        elif k=='if':
            c,x,ei,e=n[3:]
            xd=not s.haslab(x[1],x[2]) and s.dead(x[1],x[2]) and s.lineof(s.T[x[1]][1])>s.lineof(s.T[c-1][1])
            ed=e and not s.haslab(e[1],e[2]) and s.dead(e[1],e[2]) and s.lineof(s.T[e[1]][1])>s.lineof(s.T[x[2]-1][1])
            pure=s.pure(a+1,c)
            if xd and not e and pure and inseq: s.rm(a,b);return
            if xd and not e and pure: s.rm(a,b,';');return
            if xd and e and not ed and pure:
                s.rm(a,ei+1); s.vis(e,False); return
            if xd: s.rm(x[1],x[2],';')
            else: s.vis(x,False)
            if e:
                if ed: s.rm(ei,e[2])
                else: s.vis(e,False)
        elif k in('while','for','switch','do'): s.vis(n[3],False)
    def isdecl(s,a):
        return False
    def seq(s,K):
        i=0
        # dead case sections: consecutive labels then statements all dead, previous statement is jump
        secs=[];cur=None
        for j,x in enumerate(K):
            if x[0]=='case':
                if j and K[j-1][0]=='case': cur.append(x)
                else: cur=[x]; secs.append(cur)
            elif cur is not None: cur.append(x)
        gone=set();prevjump=True
        for q,sec in enumerate(secs):
            body=[x for x in sec if x[0]!='case']
            if body:
                la=body[-1]; 
                jump=la[0]=='s' and s.T[la[1]][0] in('break','return','goto','continue')
                lab=any(s.haslab(x[1],x[2]) or x[0] in('label','pp') for x in body)
                if not lab and s.dead(body[0][1],body[-1][2]) and prevjump and jump and all(not s.lc.get(s.lineof(s.T[x[1]][1]),0) for x in sec) and s.T[sec[0][1]][0]=='case' and not any(s.T[x[1]][0]=='default' for x in sec):
                    s.rm(sec[0][1],sec[-1][2]); gone.update(id(x) for x in sec); continue
                prevjump=jump
            else: prevjump=False
        for x in K:
            if id(x) not in gone: s.vis(x,True)
def process(f):
    src=open(f,encoding='latin-1').read()
    lc={int(k):v for k,v in cov.get(f,{}).items()}
    if not lc: return None
    import bisect
    nl=[m.start() for m in re.finditer('\n',src)]
    lineof=lambda p: bisect.bisect_left(nl,p)+1
    funcs=[]
    for m in re.finditer(r'(?m)^\{[ \t]*$',src):
        e=src.find('\n}',m.start())
        if e<0: continue
        e+=2
        T=toks(src[m.start():e],m.start()); p=P(T,lineof,lc)
        pre=src[:m.start()].rstrip()
        if not pre.endswith((')',';','*/')): continue
        try:
            n=p.st()
            if p.i!=len(T): raise ValueError('len')
            if p.dead(0,len(T)) and not p.haslab(0,0):
                p.ed=[(T[0][2],T[-1][1],'\n')]
            else: p.seq(n[3])
        except (ValueError,AssertionError,IndexError,TypeError) as x: print('skip',f,lineof(m.start()),repr(x)); continue
        if p.ed: funcs.append((m.start(),e,p.ed))
    return src,funcs
def apply(src,funcs,bad):
    out=[];p=0;mp=[]
    for i,(a,b,ed) in enumerate(funcs):
        if i in bad: continue
        for x,y,r in sorted(ed):
            if x<p: continue
            out.append(src[p:x]); cut=src[x:y]
            out.append((r if r!='\n' else '')+'\n'*cut.count('\n')); p=y
    out.append(src[p:]); return ''.join(out)
D='-DPROGRAM="bash" -DCONF_HOSTTYPE="x86_64" -DCONF_OSTYPE="linux-gnu" -DCONF_MACHTYPE="x86_64-pc-linux-gnu" -DCONF_VENDOR="pc" -DLOCALEDIR="/usr/local/share/locale" -DPACKAGE="bash" -DSHELL -DHAVE_CONFIG_H -I. -Iinclude -Ilib -Ibuiltins -Ilib/sh -Ilib/glob'.split()
def comp(f):
    g={'lib/glob/glob_loop.c':'lib/glob/glob.c','lib/glob/sm_loop.c':'lib/glob/smatch.c'}.get(f,f)
    if f.endswith('.def'):
        subprocess.run(['./mkbuiltins','-D','.',os.path.basename(f)],cwd='builtins'); g=f[:-3]+'c'
    if f=='parse.y':
        q=subprocess.run(['yacc','-d',f],capture_output=True,text=True)
        if q.returncode: return q.stderr
        g='y.tab.c'
    q=subprocess.run(['gcc','-fsyntax-only','-w']+D+[g],capture_output=True,text=True)
    return q.stderr if q.returncode else ''
def one(f):
    r=process(f)
    if not r or not r[1]: return f,'none'
    src,funcs=r;bad=set()
    for it in range(25):
        open(f,'w',encoding='latin-1').write(apply(src,funcs,bad))
        e=comp(f)
        if not e: return f,f'{len(funcs)} ok, reverted {len(bad)}'
        ls=[int(x) for x in re.findall(re.escape(os.path.basename(f))+r':(\d+)[:.]',e)]
        b0=len(bad)
        for i,(a,b,ed) in enumerate(funcs):
            la=src.count('\n',0,a)+1;lb=src.count('\n',0,b)+1
            if any(la<=l<=lb for l in ls): bad.add(i)
        if len(bad)==b0: break
    open(f,'w',encoding='latin-1').write(src); return f,'FAILED '+e[:300]
if __name__=='__main__':
    from multiprocessing import Pool
    fs=[f for f in cov if os.path.exists(f) and f!='sig.c']
    if 'parse.y' in fs: print(one('parse.y')); fs.remove('parse.y')
    for f in ('lib/glob/glob_loop.c','lib/glob/sm_loop.c'): print(one(f)); fs.remove(f)
    with Pool(5) as p:
        for r in p.imap_unordered(one,fs): print(*r) if 'none' not in r[1] else 0
