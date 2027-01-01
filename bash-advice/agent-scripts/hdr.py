import sys,os,re,glob,time,subprocess,concurrent.futures as cf
import dev
d=sys.argv[1]; T0=time.time(); L=float(sys.argv[2])
dev.gen(d)
S=dev.srcs(d)+["mksyntax.c","builtins/mkbuiltins.c","support/mksignames.c","support/signames.c"]
def ok(fs):
    def one(s): return dev.sh(d,["gcc",*dev.CF,"-Werror=implicit-function-declaration","-Werror=int-conversion","-fsyntax-only",s])[0]
    with cf.ThreadPoolExecutor(5) as p:
        fu=[p.submit(one,s) for s in fs]
        r=True
        for f in cf.as_completed(fu):
            if f.result():
                r=False
                for g in fu: g.cancel()
                break
        return r
H=[h for h in subprocess.check_output(["git","-C",d,"ls-files","*.h"],text=True).split()]
pri="pcomplete alias assoc array siglist mailcheck ocache memalloc maxpath posixselect shmbchar gettext typemax stat-time unlocked-io stdckdint intprops-internal systimes redir timer shmbutil posixtime filecntl bashintl test input bashgetopt collsyms xmalloc hashcmd".split()
H.sort(key=lambda h: pri.index(os.path.basename(h)[:-2]) if os.path.basename(h)[:-2] in pri else 99)
A=[p for p in subprocess.check_output(["git","-C",d,"ls-files"],text=True).split() if p.endswith((".c",".h",".def",".y"))]
A+=["y.tab.c","builtins/builtins.c"]+[x[:-3]+"c" for x in A if x.endswith(".def") and "reserved" not in x]
rm=[]
for h in H:
    if time.time()-T0>L: break
    b=os.path.basename(h); R=re.compile(r'(?m)^[ \t]*#[ \t]*include[ \t]+["<](?:[\w./]*/)?'+re.escape(b)+r'[">].*\n'); sv={}
    for a in A:
        p=os.path.join(d,a)
        if not os.path.exists(p): continue
        s=open(p,encoding="latin-1").read(); u=R.sub("",s)
        if u!=s: sv[p]=s; open(p,"w",encoding="latin-1").write(u)
    hp=os.path.join(d,h); hs=open(hp,encoding="latin-1").read() if os.path.exists(hp) else None
    if hs is None: continue
    os.remove(hp)
    if ok(S): rm.append(h)
    else:
        open(hp,"w",encoding="latin-1").write(hs)
        for p,s in sv.items(): open(p,"w",encoding="latin-1").write(s)
print("removed",rm)
