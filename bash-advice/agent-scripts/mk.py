#!/usr/bin/env python3
# mk.py DIR: write reduced Makefiles for the files present
import sys,os,re,subprocess
d=sys.argv[1]
g=lambda f: subprocess.check_output(["git","-C",d,"show","07867f8:"+f],text=True).split("\n")
o=g("Makefile"); b=g("builtins/Makefile")
ex=lambda p: os.path.exists(os.path.join(d,p))
gen={"y.tab.c","syntax.c"}
def issub(s,l):
    it=iter(l); return all(c in it for c in s)
out=[]
def words(lo,hi,name,f):
    res=[]
    for i in range(lo-1,hi):
        ws=[w for w in re.sub(r'^[A-Z_]+\s*=','',o[i] if f!='b' else b[i]).rstrip("\\").split()]
        keep=[w for w in ws if chk(w)]
        if keep: res.append((i," ".join(keep)))
    return res
def chk(w):
    w=w.replace("${SH_LIBSRC}","lib/sh").replace("$(GLOB_LIBSRC)","lib/glob").replace("$(TILDE_LIBSRC)","lib/tilde").replace("$(DEFDIR)","builtins").replace("$(srcdir)","builtins")
    if w=="parse.y" or w.endswith("_loop.c") or w.endswith(".h") or 'mkbuiltins' in w: return False
    if w.endswith(".o"): return ex(w[:-2]+".def") or ex(w[:-2]+".c") and w[:-2].split("/")[-1] in("common","evalstring","evalfile","bashgetopt")
    return w in gen or "$" not in w and ex(w)
def emit(lst,i,s):
    src=(b if lst is B else o)[i]
    assert issub(re.sub(r'\s','',s),re.sub(r'\s','',src)),(s,src)
    lst.append((i,s))
def fix(ws,f):
    # replace var refs kept
    return ws
A=[];B=[]
def L(lst,n,s): emit(lst,n-1,s)
def lst(A,lo,hi,name):
    r=words(lo,hi,name,'b' if A is B else 'o')
    # first line must carry "name ="
    first=lo-1
    if r and r[0][0]==first: r[0]=(first,name+" = "+r[0][1])
    else: r.insert(0,(first,name+" = "))
    for k,(i,s) in enumerate(r): emit(A,i,s+(" \\" if k<len(r)-1 else ""))
def f(p,src=o):
    return next(i+1 for i,l in enumerate(src) if re.search(p,l))
L(A,f(r'^Program = '),"Program = bash")
L(A,f(r'^DEFS = '),"DEFS = -DHAVE_CONFIG_H")
L(A,f(r'^LOCAL_DEFS = '),"LOCAL_DEFS = -DSHELL")
n=f(r'^BASE_CCFLAGS'); L(A,n,"FLAGS = $(LOCAL_DEFS) \\"); L(A,n+1,"$(DEFS) $(INCLUDES)")
L(A,f(r'^INCLUDES = '),"INCLUDES = -I. -I$(BASHINCDIR) -I$(LIBSRC)")
L(A,f(r'^LIBSUBDIR = '),"LIBSUBDIR = lib")
L(A,f(r'^LIBSRC = '),"LIBSRC = $(LIBSUBDIR)")
L(A,f(r'^SH_LIBSRC = '),"SH_LIBSRC = $(LIBSRC)/sh")
lst(A,228,266,"LIB")
L(A,f(r'^GLOB_LIBSRC = '),"GLOB_LIBSRC = $(LIBSRC)/glob")
lst(A,373,376,"LB")

L(A,f(r'^TILDE_LIBSRC = '),"TILDE_LIBSRC = $(LIBSRC)/tilde")
L(A,392,"LD = $(TILDE_LIBSRC)/tilde.c")
L(A,448,"BASHINCDIR = include")
L(A,472,"LIBS = $(LIB) $(LB)")
lst(A,480,487,"CS")
L(A,498,"S = $(CS) $(SS)")
L(A,f(r'^SIGNAMES_H'),"SS = signames.h")
L(A,f(r'^DEFDIR = '),"DEFDIR = builtins")
L(A,f(r'^BUILTIN_SRCDIR='),"SRC=builtins")
n=f(r'^BUILTIN_C_SRC'); L(A,n,"BI = $(SRC)/builtins.c $(SRC)/common.c \\"); L(A,n+1,"$(SRC)/evalstring.c $(SRC)/evalfile.c \\"); L(A,n+2,"$(SRC)/bashgetopt.c")
n=f(r'^BUILTIN_OBJS'); lst(A,n,n+13,"BS"); i,s=A[-1]
if i==n+12: A[-1]=(i,s+" $(BI)")
else: A[-1]=(i,s+" \\"); L(A,n+13,"$(BI)")
L(A,f(r"^SUPPORT_SRC"),"SUPPORT_SRC = support/")
L(A,633,"$(Program): .build")
L(A,635,"\t$(CC) $(BS) $(LD) $(FLAGS) -o $(Program) $(CS) $(LIBS)")
L(A,639,".build: $(S) $(DEFDIR)/builtext.h")
L(A,f(r'^#y.tab.c: parse.y'),"y.tab.c: parse.y")
L(A,f(r'^#.*YACC. -d'),"\t$(YACC) -d parse.y")

n=f(r'^signames.o:'); L(A,n,"signames.o:"); L(A,n+2,"\t$(CC) $(FLAGS) -c $(SUPPORT_SRC)signames.c")
n=f(r'^mksignames.o:'); L(A,n,"mksignames.o:"); L(A,n+2,"\t$(CC) $(FLAGS) -c $(SUPPORT_SRC)mksignames.c")
n=f(r'^mksignames\$'); L(A,n,"mksignames: mksignames.o signames.o"); L(A,n+2,"\t$(CC) -o $@ mksignames.o signames.o")
n=f(r'^mksyntax\$'); L(A,n,"mksyntax:"); L(A,n+2,"\t${CC} ${FLAGS} -o $@ mksyntax.c")
n=f(r'^lsignames.h:'); L(A,n,"signames.h: mksignames"); L(A,n+2,"\t./mksignames $@")
n=f(r'^syntax.c:'); L(A,n,"syntax.c: mksyntax"); L(A,n+2,"\t./mksyntax -o $@")
n=f(r'^\$\{DEFDIR\}/builtext.h:'); L(A,n,"${DEFDIR}/builtext.h: y.tab.c" if 0 else "${DEFDIR}/builtext.h: $(S)"); L(A,n+1,"\t(cd $(DEFDIR) && $(MAKE))")
o_=o
L(B,62,"CFLAGS = ") ; B.pop()
L(B,f(r'^srcdir',b),"srcdir = .")
L(B,68,"DEFS = -DHAVE_CONFIG_H")
L(B,69,"LOCAL_DEFS = -DSHELL")
L(B,98,"INCLUDES = -I. -I.. -I../include -I../lib") if 0 else None
L(B,f(r'^BASHINCDIR',b),"BASHINCDIR = ../include") if 0 else L(B,f(r'^BASHINCDIR',b),"BASHINCDIR = ${topdir}/include")
L(B,98,"INCLUDES = -I. -I.. -I$(BASHINCDIR) -I$(topdir)/lib")
n=f(r"^BASE_CCFLAGS",b); L(B,n,"CFLAGS = $(DEFS) $(LOCAL_DEFS) \\"); L(B,n+1,"${INCLUDES}"); L(B,112,"MKBUILTINS = mkbuiltins")
B.insert(1,(24+next(i for i,l in enumerate(b[24:]) if l.startswith('topdir')),"topdir = .."))
L(B,125,"def:") ; B.pop(); L(B,125,"do: builtins.c") if 0 else L(B,125,"o:")
L(B,128,"\t$(CC) -c $(CFLAGS) *.c")
lst(B,141,155,"DEFSRC")
L(B,196,"builtins.c: $(MKBUILTINS)")
L(B,198,"\tNEW_BUILTEXT=builtext.h NEW_BUILTINS=builtins.c ; \\")
L(B,199,"\t./$(MKBUILTINS) -externfile $$NEW_BUILTEXT \\")
L(B,201,"\t-structfile $$NEW_BUILTINS \\")
L(B,202,"\t$(DEFSRC)")
n=f(r"^builtins.o: builtins.c",b); L(B,n,"o: builtins.c")

for lst_,src,p in ((A,o,"Makefile"),(B,b,"builtins/Makefile")):
    lst_.sort(key=lambda z:z[0])
    open(os.path.join(d,p),"w").write("\n".join(s for _,s in lst_)+"\n")
