#!/usr/bin/env python3
# dev.py DIR [extra cflags]: incremental parallel build in DIR (objects in DIR/.o)
import sys,os,subprocess,glob,concurrent.futures as cf,hashlib
CF="-w -I. -Iinclude -Ilib -Ibuiltins -DHAVE_CONFIG_H -DSHELL".split()
def sh(d,c):
    r=subprocess.run(c,shell=isinstance(c,str),cwd=d,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    return r.returncode,r.stdout.decode(errors='replace')
GEN="""gcc %s -DBUILDTOOL support/mksignames.c support/signames.c -o mksignames && ./mksignames lsignames.h && cp lsignames.h signames.h
gcc %s mksyntax.c -o mksyntax && ./mksyntax -o syntax.c
yacc -d parse.y 2>/dev/null
gcc %s builtins/mkbuiltins.c -o mkbuiltins && cd builtins && ../mkbuiltins -externfile builtext.h -structfile builtins.c *.def"""
def gen(d):
    cfj=" ".join(CF)
    for l in GEN.split("\n"):
        r,o=sh(d,l.replace("%s",cfj))
        if r: return l+"\n"+o
def srcs(d):
    sk={"mksyntax.c","builtins/mkbuiltins.c","support/mksignames.c","support/signames.c"}
    s=[]
    for p in ("*.c","builtins/*.c","lib/*/*.c"): s+=glob.glob(p,root_dir=d)
    return sorted(x for x in s if x not in sk and not x.endswith("_loop.c"))
def build(d,extra=["-O0"],only=None,ld=[]):
    e=gen(d)
    if e: return e
    os.makedirs(d+"/.o",exist_ok=True)
    errs=[]
    S=srcs(d)
    def one(s):
        o=".o/"+s.replace("/","_")[:-2]+".o"
        r,out=sh(d,["gcc",*CF,*extra,"-c",s,"-o",o])
        if r: errs.append(out)
        return o
    with cf.ThreadPoolExecutor(5) as p: O=list(p.map(one,S))
    if errs: return "\n".join(errs)
    r,out=sh(d,["gcc",*extra,*ld,"-o","bash",*O,"-ldl"])
    if r: return out
if __name__=="__main__":
    e=build(sys.argv[1],sys.argv[2:] or ["-O0"])
    if e: print("\n".join(l for l in e.split("\n") if "error" in l or "undefined" in l or 'multiple' in l)[:6000] or e[:3000]); sys.exit(1)
