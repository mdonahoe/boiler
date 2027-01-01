#!/usr/bin/env python3
import sys,re,os,subprocess,glob,json,gzip,collections,shutil,concurrent.futures as cf
import dev,tst
TOK=re.compile(r'''(?P<ws>\s+|/\*.*?\*/|//[^\n]*|(?<![^\n])[ \t]*\#(?:\\\n|[^\n])*)|(?P<str>"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')|(?P<id>[A-Za-z_]\w*)|(?P<num>\d[\w.]*)|(?P<op>\+\+|--|<<=|>>=|[-+*/%&|^]=|==|!=|<=|>=|->|&&|\|\||.)''',re.S)
class T:
    __slots__=("s","a","b","k")
    def __init__(x,s,a,b,k): x.s=s;x.a=a;x.b=b;x.k=k
def toks(src,lo,hi):
    r=[];p=lo
    while p<hi:
        m=TOK.match(src,p,hi)
        if not m: p+=1; continue
        if m.lastgroup!="ws": r.append(T(m.group(),m.start(),m.end(),m.lastgroup))
        p=m.end()
    return r
class N:
    def __init__(s_,k,a,b,**kw): s_.k=k;s_.a=a;s_.b=b;s_.__dict__.update(kw)
class P:
    def __init__(p,t): p.t=t;p.i=0
    def paren(p):
        d=0;a=p.i
        while True:
            s=p.t[p.i].s;p.i+=1
            if s in"([{" and len(s)==1: d+=1
            elif s in")]}" and len(s)==1:
                d-=1
                if d==0: return p.t[a].a,p.t[p.i-1].b
    def stmt(p):
        t=p.t[p.i]; s=t.s; a=t.a
        if s=="{":
            p.i+=1;L=[]
            while p.t[p.i].s!="}": L.append(p.stmt())
            p.i+=1
            return N("block",a,p.t[p.i-1].b,l=L)
        if s==";": p.i+=1; return N("empty",a,t.b)
        if s=="if":
            p.i+=1;c=p.paren();x=p.stmt();e=None;ea=None
            if p.i<len(p.t) and p.t[p.i].s=="else": ea=p.t[p.i].a;p.i+=1;e=p.stmt()
            return N("if",a,(e or x).b,c=c,x=x,e=e,ea=ea)
        if s in("while","for","switch"):
            p.i+=1;c=p.paren();x=p.stmt(); return N(s,a,x.b,c=c,x=x)
        if s=="do":
            p.i+=1;x=p.stmt();assert p.t[p.i].s=="while";p.i+=1;c=p.paren()
            if p.t[p.i].s==";":p.i+=1
            return N("do",a,p.t[p.i-1].b,c=c,x=x)
        if s in("case","default") or (t.k=="id" and p.t[p.i+1].s==":" ):
            d=0
            while p.t[p.i].s!=":" : p.i+=1
            p.i+=1
            return N("label",a,p.t[p.i-1].b,name=s)
        d=0;st=p.i
        while True:
            q=p.t[p.i].s
            if len(q)==1 and q in "([{":
                if q=="{" and d==0 and p.i>st and p.t[p.i-1].s==")":
                    x=p.stmt(); return N("macro",a,x.b)
                p.paren(); continue
            if q=="}" : raise Exception("brace")
            p.i+=1
            if q==";": return N("expr",a,p.t[p.i-1].b)
FN=re.compile(r'(?m)^\{')
def functions(src):
    r=[]
    for m in FN.finditer(src):
        # match closing at column 0
        e=src.find("\n}",m.start())
        if e<0: continue
        e+=2
        for _ in range(60):
            dd=0
            for t in toks(src,m.start(),e): dd+=(t.s=="{")-(t.s=="}")
            if dd<=0: break
            e2=src.find("\n}",e)
            if e2<0: break
            e=e2+2
        if r and m.start()<r[-1][3]: continue
        pre=src[:m.start()].rstrip()
        if pre.endswith("=") : continue
        # start of header: previous blank line / } / ;
        hs=max(src.rfind("\n\n",0,len(pre)),src.rfind("\n}\n",0,len(pre))+1,src.rfind("*/\n",0,len(pre))+1)
        h=src[hs:m.start()]
        n=re.search(r'(\w+)\s*\(',h)
        if not n or "=" in h.split("(")[0] or 'struct' in h and '(' not in h: continue
        st=hs
        while st<m.start() and src[st] in"\n/ }": st+=1
        r.append((n.group(1),st,m.start(),e))
    return r
def coverage(d,keep=False):
    for f in glob.glob(d+"/.o/*.gc*"): os.remove(f)
    e=dev.build(d,["-O0","--coverage"])
    if e: return None,e
    n,f=tst.test(d)
    cov=collections.defaultdict(dict); funcs={}
    gs=glob.glob(d+"/.o/*.gcno")
    def one(g):
        r=subprocess.run(["gcov","--json-format","--stdout",g],cwd=d,capture_output=True,text=True).stdout
        out=[]
        for l in r.split("\n"):
            if l.strip(): out.append(json.loads(l))
        return out
    with cf.ThreadPoolExecutor(5) as p:
        for o in p.map(one,gs):
            for j in o:
                for F in j["files"]:
                    n=F["file"]
                    if n.startswith("./") or "/" not in n:
                        b=os.path.basename(n)
                        n="builtins/"+b if b.endswith(".def") else b
                    n=os.path.normpath(n)
                    c=cov[n]
                    for L in F["lines"]: c[L["line_number"]]=max(c.get(L["line_number"],0),L["count"])
                    for fu in F["functions"]: funcs[(n,fu["name"])]=max(funcs.get((n,fu["name"]),0),fu["execution_count"])
    return (cov,funcs,f),None
IMP=re.compile(r'\+\+|--|(?<![=!<>])=(?!=)|[-+*/|&^]=')
CALL=re.compile(r'\b([a-z_]\w*)\s*\(')
PURE=set("strcmp strlen STREQ strchr legal_identifier sizeof strncmp absolute_program find_variable isatty file_isdir directory_exists legal_number mbschr var_lookup assignment strpbrk".split())
def side(c):
    c2=re.sub(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'','0',c)
    return bool(IMP.search(c2)) or any(x not in PURE for x in CALL.findall(c2))
def prune(src,cov,funcs,f,loose=True):
    nl=[0]
    for m in re.finditer("\n",src): nl.append(m.end())
    import bisect
    ln=lambda p: bisect.bisect_right(nl,p)
    cuts=[]
    def cnt(a,b):
        v=[cov[x] for x in range(ln(a),ln(b-1)+1) if x in cov]
        return max(v) if v else None
    def dead(n): 
        return n.k!="label" and cnt(n.a,n.b)==0
    def kill(n,need):
        if need:
            # leave an empty statement
            if n.k=="empty": return
            if n.k=="block":
                z=[t for t in toks(src,n.a,n.b) if t.s==";"]
                if z: cuts.append((n.a,z[-1].a)); cuts.append((z[-1].b,n.b))
            else:
                q=n.b-1
                if q<0: q=n.b-1; 
                if src[q]==";" : cuts.append((n.a,q)); 
                else: # ends with }
                    o=src.find("{",n.a,n.b); cuts.append((n.a,o)); cuts.append((o+1,n.b-1))
        else: cuts.append((n.a,n.b))
    def stm(n,need=False):
        k=n.k
        if k=="block": lis(n.l,body)
        elif k=="if":
            c=src[n.c[0]:n.c[1]]; ic=cnt(n.a,n.a+2); xd=dead(n.x) or n.x.k=="empty"; ed=n.e is not None and (dead(n.e) or n.e.k=="empty")
            xc=cnt(n.x.a,n.x.b) if n.x.k!="block" else next((cnt(z.a,z.a+1) for z in n.x.l if cnt(z.a,z.a+1) is not None and z.k!="label"),None)
            s=side(c)
            sepline=ln(n.x.a)>ln(n.c[1]-1)
            if sepline and xd:
                if n.e is None:
                    if not s: kill(n,need)
                    elif n.x.k!="block" and src.rfind("\n",0,n.x.b)>=0: kill(n.x,True)
                    else: kill(n.x,True)
                elif ed:
                    if s: kill(n.x,True); cuts.append((n.ea,n.b))
                    else: kill(n,need)
                else: kill(n.x,True); stm(n.e,True)
                return
            always=sepline and ic and xc==ic and not s and n.x.k!="expr2"
            if n.e is not None and ed:
                cuts.append((n.ea,n.b))
                if always: cuts.append((n.a,n.c[1]))
            elif n.e is None and always and ic>50: cuts.append((n.a,n.c[1]))
            elif n.e is not None: stm(n.e,True)
            stm(n.x,True)
        elif k in("while","for","do","switch"):
            if dead(n.x) and k!="switch" and ln(n.x.a)>ln(n.c[1]-1) and k!="do": kill(n.x,True)
            else: stm(n.x,True)
    body=[""]
    def lis(L,body):
        # drop dead statements; labels preceding dead statement
        for i,n in enumerate(L):
            if n.k=="label":
                j=i+1
                while j<len(L) and L[j].k!="label" and (dead(L[j]) or L[j].k=="empty"): j+=1
                isdead=i+1<len(L) and L[i+1].k!="label" and dead(L[i+1]) 
                # run of stacked labels ahead of dead stmt
                q=i+1
                while q<len(L) and L[q].k=="label": q+=1
                isdead=q<len(L) and dead(L[q])
                if isdead and (n.name in("case","default") or len(re.findall(r'goto\s+'+n.name+r'\b',src[fa:fb]))==sum(1 for m in re.finditer(r'goto\s+'+n.name+r'\b',src[fa:fb]) if cov.get(ln(fa+m.start()),0)==0)):
                    if n.name!="default" or True: cuts.append((n.a,n.b))
                continue
            if dead(n):
                prevlab=i>0 and L[i-1].k=="label"
                last=i==len(L)-1 or all(dead(z) for z in L[i+1:])
                kill(n,prevlab and last and not True)
            else: stm(n)
    for name,h,o,e in functions(src):
        fc=funcs.get((f,name))
        fa,fb=o,e
        if fc is None: continue
        if fc==0:
            cuts.append((o+1,e-1)); continue
        try: 
            p=P(toks(src,o,e)); n=p.stmt()
        except Exception as x:
            print("parse",f,name,repr(x)); continue
        lis(n.l,None)
    return apply(src,cuts)
def apply(src,cuts):
    cuts=sorted((a,b) for a,b in cuts if b>a); out=[];p=0
    for a,b in cuts:
        if a<p: a=p
        if b<=p: continue
        out.append(src[p:a])
        # keep newlines only minimally: if cut spans lines and both remnants nonblank, keep one newline
        if "\n" in src[a:b]: out.append("\n")
        p=b
    out.append(src[p:])
    s="".join(out)
    return re.sub(r'[ \t]+\n','\n',re.sub(r'\n[ \t]*(?:\n[ \t]*){2,}\n','\n\n',s))
def rd(p): return open(p,encoding="latin-1").read()
def wr(p,s): open(p,"w",encoding="latin-1").write(s)
def run(d,verbose=True):
    for n in glob.glob(d+"/*.[cy]")+glob.glob(d+"/builtins/*.def")+glob.glob(d+"/builtins/*.c")+glob.glob(d+"/lib/*/*.c"):
        t=rd(n); u=re.sub(r"(?m)(^(?:[ \t]+[^\n]*|else)\n)\{\n\}$",r"\1;",t)
        if u!=t: wr(n,u)
    base,e=coverage(d)
    if e: print(e[:3000]); return
    cov,funcs,f=base; bad={x[0] for x in f}
    print("baseline fails",len(bad))
    old={};new={}
    for n in list(cov):
        p=os.path.join(d,n)
        if n.endswith(("_loop.c",".h")) or not os.path.exists(p) or n.startswith("/") or n in("y.tab.c","syntax.c","builtins/builtins.c","stubs.c","sig.c"): continue
        old[n]=rd(p); pass
        old[n]=rd(p) if 0 else old[n]
        try: new[n]=prune(old[n],cov[n],funcs,n)
        except Exception as x: print("ERR",n,repr(x)); new[n]=old[n]
    def attempt(S):
        for n in old: wr(os.path.join(d,n),new[n] if n in S else old[n])
        e=dev.build(d,["-O0"])
        if e: return e
        n,f=tst.test(d)
        b={x[0] for x in f}-bad
        return sorted(b)[:5] if b else None
    todo=[n for n in old if new[n]!=old[n]]
    r=attempt(todo)
    if r is None: print("all ok")
    else:
        print("first try",r if isinstance(r,list) else r[-1500:] )
        good=[]
        if isinstance(r,str):
            brk={x for x in re.findall(r'(?m)^(\S+?):\d+:\d+: error',r)}
            brk={os.path.normpath(x) for x in brk}|{"builtins/"+os.path.basename(x) for x in brk}
            good=[n for n in todo if n not in brk]
            r2=attempt(good)
            if r2 is None: print("broken files",brk&set(todo)); return
            print("second",r2 if isinstance(r2,list) else r2[-600:]); todo=good
        def bis(S,G):
            if not S: return G
            r=attempt(G+S)
            if r is None: return G+S
            if len(S)==1: print("bad",S,r if isinstance(r,list) else r[-300:]); return G
            h=len(S)//2
            G=bis(S[:h],G); return bis(S[h:],G)
        good=bis(todo,[]); print(attempt(good))
    return
if __name__=="__main__": run(sys.argv[1])
