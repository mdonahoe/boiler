#!/usr/bin/env python3
# settle.py DIR: resolve #if groups that always go one way, over all TUs, and drop never-included headers
import sys,re,os,subprocess,glob,concurrent.futures as cf,collections,shutil
import dev
d=os.path.abspath(sys.argv[1]); t=d.rstrip("/")+".settle"
shutil.rmtree(t,ignore_errors=True); shutil.copytree(d,t,ignore=shutil.ignore_patterns(".git",".o"))
e=dev.gen(d)
if e: print(e[:2000]); sys.exit(1)
files=[f for f in subprocess.check_output(["git","-C",d,"ls-files"],text=True).split("\n") if f.endswith((".c",".h",".def",".y")) and os.path.exists(d+"/"+f)]
D=re.compile(r'^\s*#\s*(ifdef|ifndef|if|elif|else|endif)\b')
ids={} ; info={}
def logical(L):
    # yield (start,end) of logical lines, tracking comments
    i=0; inc=False
    while i<len(L):
        j=i
        while L[j].endswith("\\") and j+1<len(L): j+=1
        s="\n".join(L[i:j+1]); start_inc=inc
        k=0; st=None
        # directive may have trailing multi-line comment
        txt=s
        pos=0
        while pos<len(txt):
            if inc:
                q=txt.find("*/",pos)
                if q<0: break
                inc=False; pos=q+2
            else:
                m=re.compile(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|//[^\n]*|/\*').search(txt,pos)
                if not m: break
                if m.group()=="/*": inc=True
                pos=m.end()
        yield i,j,start_inc
        i=j+1
src={}
for fi,f in enumerate(files):
    L=open(d+"/"+f,encoding="latin-1").read().split("\n"); src[f]=L
    out=[];stack=[];groups=[]
    for i,j,inc in logical(L):
        out+=L[i:j+1]
        if inc: continue
        m=D.match(L[i])
        if not m: continue
        k=m.group(1)
        # if line opens an unfinished comment, place the marker after: skip marker => treat unknown
        open_c=L[j].count("/*")>L[j].count("*/")
        if k in("if","ifdef","ifndef"):
            g={"parts":[(i,j,k)],"bad":open_c}; groups.append(g); stack.append(g)
        elif k=="endif":
            g=stack.pop(); g["end"]=(i,j); g["bad"]|=open_c; continue
        else:
            stack[-1]["parts"].append((i,j,k)); stack[-1]["bad"]|=open_c; 
        g=stack[-1]
        if not open_c: out.append(f"#pragma BRX {fi} {groups.index(g)} {len(g['parts'])-1}")
    info[f]=groups
    open(t+"/"+f,"w",encoding="latin-1").write("\n".join(out))
# groups entry marker: the enclosing group's hit tells; entry with no branch taken detection: put a count using line before #if
def regen():
    return dev.gen(t)
# .def and .y pass through generators: run originals generators then preprocess
e=regen()
if e: print("gen",e[:3000]); sys.exit(1)
hits=collections.defaultdict(set); used=set()
def pp(s):
    r=subprocess.run(["gcc",*dev.CF,"-E","-o","-",s],cwd=t,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    return r.stdout.decode("latin-1")
S=dev.srcs(t)+["mksyntax.c","builtins/mkbuiltins.c","support/mksignames.c","support/signames.c"]
with cf.ThreadPoolExecutor(4) as p:
    for o in p.map(pp,S):
        seq=re.findall(r'#pragma BRX (\d+) (\d+) (\d+)',o)
        for a,b,c in seq: hits[(int(a),int(b))].add(int(c))
        used|=set(os.path.normpath(x) for x in re.findall(r'^# \d+ "([^"<]+)"',o,re.M))
ch=0
for fi,f in enumerate(files):
    L=src[f]; kill=set(); groups=info[f]; 
    if f.endswith((".h",)) or f.endswith("_loop.c"):
        b=os.path.normpath(f)
        if not any(u==b or os.path.normpath(os.path.join(t,u))==t+"/"+b or u.endswith("../"+b) for u in used):
            print("unused",f); os.remove(d+"/"+f); continue
    for gi,g in enumerate(groups):
        if g["bad"]: continue
        h=hits.get((fi,gi),set())
        ps=g["parts"]; n=len(ps); ends=[p[0] for p in ps[1:]]+[g["end"][0]]
        # include guards: '#if !defined' taken in the first inclusion; repeated inclusion not seen => treated as always taken; keep guards
        guard=f.endswith(".h") and ps[0][0]<60 and re.match(r'^\s*#\s*(ifndef|if\s*!\s*defined)',L[ps[0][0]]) and all(not L[x].strip() for x in range(g["end"][1]+1,len(L))) 
        if guard: continue
        if f.endswith("_loop.c") or len(h)>1 : 
            for k in range(n):
                if k not in h and not f.endswith("_loop.c"): kill|=set(range(ps[k][1]+1,ends[k]))
            continue
        if len(h)==1:
            k=h.pop()
            # conditionally none? a group w/o else may be entered yet not taken: detect by define-once idiom
            if ps[-1][2]!="else":
                txt=L[ps[k][0]]
                body="\n".join(L[ps[k][1]+1:ends[k]])
                if f.endswith(".h") and re.search(r'^\s*#\s*ifndef|!\s*defined',txt) and re.search(r'^\s*#\s*define|typedef',body,re.M):
                    m=re.search(r'(?:ifndef\s+|defined\s*\(?\s*)(\w+)',txt)
                    if m and re.search(r'#\s*define\s+'+m.group(1)+r'\b',body): continue
            for q in range(n):
                kill|=set(range(ps[q][0],ps[q][1]+1))
                if q!=k: kill|=set(range(ps[q][1]+1,ends[q]))
            kill|=set(range(g["end"][0],g["end"][1]+1))
        else:
            kill|=set(range(ps[0][0],g["end"][1]+1))
    if kill:
        ch+=len(kill)
        open(d+"/"+f,"w",encoding="latin-1").write("\n".join(l for i,l in enumerate(L) if i not in kill))
print("removed",ch)
shutil.rmtree(t,ignore_errors=True)
