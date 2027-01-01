import sys,re,os,subprocess,glob
import dev,tst,prune
from prune import rd,wr
d=sys.argv[1]
def files(): return [f for f in subprocess.check_output(["git","-C",d,"ls-files"],text=True).split("\n") if f.endswith((".c",".h",".def",".y")) and os.path.exists(d+"/"+f) and f not in("mksyntax.c","builtins/mkbuiltins.c","support/mksignames.c","support/signames.c")]
def step():
    fs=files(); src={f:rd(d+"/"+f) for f in fs}; old=dict(src)
    real=dev.sh; 
    for o in glob.glob(d+"/.o/*.o"): os.remove(o)
    r=[]
    osh=dev.sh
    def sh(d_,c):
        x=osh(d_,c); r.append(x[1]); return x
    dev.sh=sh
    dev.CF=[c for c in dev.CF if c!="-w"]
    e=dev.build(d,["-O0","-Wunused-function","-Wunused-variable","-Wunused-label","-Wno-implicit-function-declaration","-ffunction-sections","-fdata-sections"],ld=["-Wl,--gc-sections,--print-gc-sections"])
    dev.sh=osh; dev.CF.append("-w")
    out="\n".join(r)
    if e: print(e[-800:]); return 0
    dead=set(re.findall(r"removing unused section '\.(?:text|data|bss|rodata|data\.rel\.local|data\.rel|data\.rel\.ro\.local)\.([\w]+)'",out))
    dead|=set(re.findall(r"‘(\w+)’ defined but not used",out))
    dead-={"y_tab"}
    uv=re.findall(r"(\S+?):(\d+):\d+: warning: unused variable ‘(\w+)’",out)
    lab=re.findall(r"(\S+?):(\d+):\d+: warning: label ‘(\w+)’ defined but not used",out)
    def norm(f):
        f=os.path.normpath(f); return "builtins/"+f if f.endswith(".def") and "/" not in f else f if f in src else "builtins/"+os.path.basename(f)
    edits={}
    for f,l,v in set(uv)|set(lab):
        edits.setdefault(norm(f),[]).append((int(l),v))
    for f,L in edits.items():
        if f not in src: continue
        ls=src[f].split("\n")
        for l,v in L:
            s=ls[l-1]
            s2=re.sub(r'^\s*'+v+r'\s*:\s*$','',s)
            s2=re.sub(r'^\s*(?:(?:static|register|const|volatile|unsigned|struct|extern)\s+)*\w+\s+\**'+v+r'(\[[^]]*\])?\s*(=[^,(]*)?;',"",s2)
            if s2==s: s2=re.sub(r',\s*\**'+v+r'\b(\[[^]]*\])?(?=\s*[,;])','',s)
            if s2==s: s2=re.sub(r'(\s)\**'+v+r'\b(\[[^]]*\])?\s*,\s*',r'\1',s)
            ls[l-1]=s2
        src[f]="\n".join(ls)
    for f in fs:
        if f.endswith("_loop.c"): continue
        s=src[f]; cuts=[(a,e) for n,a,o,e in prune.functions(s) if n in dead]
        for v in dead:
            for m in re.finditer(r'(?m)^(?:(?:static|const|volatile|unsigned|struct|register)\s+)*\w+[\s*]+(?:const\s+)?'+v+r'\b[^;(]*;[^\n]*',s):
                if "{" in m.group() and "}" not in m.group(): continue
                cuts.append((m.start(),m.end()))
        src[f]=prune.apply(s,cuts) if cuts else s
    # prototypes of names nowhere else used
    import collections
    alltxt="\n".join(re.sub(r'/\*.*?\*/',' ',s,flags=re.S) for s in src.values())
    cnt=collections.Counter(re.findall(r'\w+',alltxt+"\n"+rd(d+"/mksyntax.c")+rd(d+"/builtins/mkbuiltins.c")))
    proto=re.compile(r'(?m)^[ \t]*(?:extern|static)\s[^;{}()"#=]*?\b(\w+)(?:\s*\((?:[^;{}#])*\)|\s*(?:\[\w*\])*)\s*;[^\n]*')
    pc=collections.Counter(m.group(1) for s in src.values() for m in proto.finditer(s))
    for f in fs:
        src[f]=proto.sub(lambda m: "" if cnt[m.group(1)]<=pc[m.group(1)] and m.group().count("/*")==m.group().count("*/") else m.group(),src[f])
        # unused one-line macros
        src[f]=re.sub(r'(?m)^[ \t]*#[ \t]*define[ \t]+(\w+)\b(?:\\\n|/\*.*?\*/|[^\n\\]|\\.)*$',lambda m:"" if cnt[m.group(1)]==1 and m.group().count("/*")==m.group().count("*/") else m.group(),src[f])
    def tryset(S):
        for f in fs: wr(d+"/"+f,src[f] if f in S else old[f])
        e=dev.build(d,["-O0"])
        if e: return e
        n,f=tst.test(d); return sorted(x[0] for x in f)[:4] or None
    ch=[f for f in fs if src[f]!=old[f]]
    good=ch
    for k in range(6):
        e=tryset(good)
        if e is None: print("gc ok",len(good),"files, dead",len(dead)); return len(good)
        if isinstance(e,list): print("fails",e); break
        brk={os.path.normpath(x) for x in re.findall(r'(?m)^(\S+?):\d+:\d+: (?:fatal )?error',e)}
        und=set(re.findall(r"undefined reference to `(\w+)'",e))
        brk|={"builtins/"+os.path.basename(x) for x in brk}
        ids=set(re.findall(r"error: ‘(\w+)’ undeclared",e))|set(re.findall(r"unknown type name ‘(\w+)’",e))|und
        for f in good:
            if any(re.search(r'\b'+i+r'\b',old[f]) and len(re.findall(r'\b'+i+r'\b',old[f]))!=len(re.findall(r'\b'+i+r'\b',src[f])) for i in ids): brk.add(f)
        print("dropping",[f for f in good if f in brk],"\n".join(l for l in e.split("\n") if "error" in l or "undefined" in l)[:500])
        g2=[f for f in good if f not in brk]
        if g2==good: print(e[:800]); break
        good=g2
    tryset([]); return 0
n=step()
