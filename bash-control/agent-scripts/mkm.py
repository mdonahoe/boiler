import re
srcs=set(open('../srcs').read().split())
L=open('../orig/Makefile',encoding='latin-1').read().split('\n')
out=[]
def g(n,t): out.append((n,t))
g(67,'srcdir = .')
g(71,'CC = gcc')
g(73,'YACC = yacc')
def find(rx,start=0):
    for i in range(start,len(L)):
        if re.search(rx,L[i]): return i+1
    raise Exception(rx)
g(find('^DEFS = '),'DEFS = -DHAVE_CONFIG_H'); g(find('^LOCAL_DEFS'),L[find('^LOCAL_DEFS')-1])
g(154,'''S = -DPROGRAM='""' -DCONF_HOSTTYPE='""' -DCONF_OSTYPE='""' -DCONF_MACHTYPE='""' -DCONF_VENDOR='""' ''')
B=find('^BASE_CCFLAGS'); g(B,'B = $(S) $(LOCAL_DEFS) \\'); g(B+1,'	  $(DEFS) $(INCLUDES)')
g(find('^INCLUDES'),'INCLUDES = -I.  -Iinclude -Ilib' if 0 else 'INCLUDES = -I.  -I$(BASHINCDIR) -I$(LIBSRC)')
g(find('^LIBSUBDIR'),'LIBSUBDIR = lib'); g(find('^BASHINCDIR'),'BASHINCDIR = ${srcdir}/include'); g(212,'LIBSRC = $(srcdir)/$(LIBSUBDIR)'); g(224,L[223]); g(364,L[363]); g(383,L[382])
def lst(a,b,name,dirs,keep,mand=()):
    first=True;n0=len(out)
    for i in range(a,b+1):
        t=re.findall(r'(?:\$[({]\w+[)}]/)?[\w.]+\.(?:c|def)\b',L[i-1])
        t=[x for x in t if (re.sub(r'\$[({]\w+[)}]',dirs,x) in srcs if keep is None else keep(x))]
        if t or i==a: g(i,(name+' = ' if i==a else '	')+' '.join(t)+(' \\' if L[i-1].endswith('\\') else ''))
    out[-1]=(out[-1][0],out[-1][1].rstrip(' \\'))
lst(228,267,'HS','lib/sh',None); lst(373,376,'L','lib/glob',None)
i=find('^TILDE_SOURCE'); lst(i,i,'D','lib/tilde',None)
lst(480,487,'C','.',lambda x: x in srcs or x in('y.tab.c','syntax.c'))
g(541,'DEFDIR = builtins')
g(find('^BUILTINS_LIBRARY = '),'LIB = $(DEFDIR)/libbuiltins.a')
g(617,'H = signames.h version.h \\'); g(618,'		  y.tab.h ${DEFDIR}/builtext.h')
g(633,'$(Program): $(I)'.replace('$(Program)','ba') if 0 else '$(Program): $(BUILTINS_DEP)')

g(634,'	$(CC) $(B) $(L) $(D) -o $(Program) $(O) $(LIBS)' if 0 else '')
g(635,'	$(CC) $(B) $(L) $(LIBS) $(D) -o $(Program) $(O) $(I)')
out[-1]=(635,'	$(CC) $(B) $(L) $(D) -o $(Program) $(O) $(LIB)')
g(498,'O+= $(I)'.replace('O+=','O =') if 0 else '')
g(695,'version.h:  ')
g(696,'	$(SHELL) $(SUPPORT_SRC)mkversion.sh -b -S ${topdir} -s $(RELSTATUS) -d $(Version) -o newversion.h \\')
g(697,'		&& mv newversion.h version.h')
g(64,'topdir = .'); g(117,'Version = 5.3'); g(119,'RELSTATUS = release'); g(74,'SHELL = /bin/sh')
g(find('^#y.tab.c: parse.y'),'y.tab.c: parse.y'); g(find(r'^#.*YACC. -d'),'	$(YACC) -d parse.y'); g(find('^#y.tab.h: y.tab.c'),'y.tab.h: y.tab.c')
g(find('^Program'),'Program = bash')
g(find('^SUPPORT_SRC'),'SUPPORT_SRC = $(srcdir)/support/')
i=find('^buildsignames.o:'); g(i,'buildsignames.o:	'); g(i+2,'	$(CC) $(B) -DBUILDTOOL -o $@ -c $(SUPPORT_SRC)signames.c')
i=find('^mksignames.o:'); g(i,'mksignames.o:	'); g(i+2,'	$(CC) $(B) -DBUILDTOOL -c $(SUPPORT_SRC)mksignames.c')
i=find(r'^mksignames\$'); g(i,'mksignames:	mksignames.o buildsignames.o'); g(i+2,'	$(CC) -o $@ mksignames.o buildsignames.o ')
i=find(r'^mksyntax\$'); g(i,'mksyntax:	'); g(i+2,'	${CC} ${B} -o $@ ${srcdir}/mksyntax.c')
i=find('^lsignames.h:'); g(i,'signames.h:   mksignames'); g(i+2,'	./mksignames $@')
i=find('^syntax.c:'); g(i,'syntax.c:	mksyntax'); g(i+2,'	./mksyntax -o $@')
i=find(r'^\$\(BUILTINS_LIBRARY\):'); g(i,'$(BUILTINS_LIBRARY): $(H)'.replace('H','H') if 0 else '$(LIB): $(DEFDIR)/builtext.h $(C)'); g(i+1,'	(cd $(DEFDIR) && $(MAKE) targets )')
i=find(r'^\$\{DEFDIR\}/builtext.h:'); g(i,'${DEFDIR}/builtext.h: '); g(i+1,'	(cd $(DEFDIR) && $(MAKE) builtext.h )')
# deps: program line
out=[(n,t) for n,t in out if n!=633 and n not in(617,618)]
g(617,'D = signames.h version.h \\' if 0 else 'E = signames.h version.h \\'); g(618,'		  ${DEFDIR}/builtext.h')
g(633,'$(Program): $(E) $(LIB)')
out=[(n,t.replace('$(O) $(LIBS) ','$(O) $(LIBS) ') ) for n,t in out]
i=find('^SYSTEM_FLAGS')
# O deps on generated c
j=find(r'^\$\(LIBDEP\): .build')
g(498,'O = $(C) $(HS)');
out.sort(key=lambda x:x[0])
open('Makefile','w').write('\n'.join(t for n,t in out if t.strip())+'\n')
# builtins/Makefile
L=open('../orig/builtins/Makefile',encoding='latin-1').read().split('\n'); out=[]
g(find('^CC ='),'CC = gcc')
for v in('AR','ARFLAGS','RM','srcdir','topdir','DEFS','LOCAL_DEFS'):
    i=find('^%s ='%v); g(i,L[i-1])
i=find('^BASHINCDIR'); g(i,L[i-1])
i=find('^INCLUDES'); g(i,'INCLUDES = -I. -I..  -I$(BASHINCDIR) -I$(topdir)/lib')
i=find('^BASE_CCFLAGS'); g(i,'BASE_CCFLAGS = $(DEFS) $(LOCAL_DEFS) ${INCLUDES}' if 0 else 'CCFLAGS = $(DEFS) $(LOCAL_DEFS) \\'); g(i+1,'	 ${INCLUDES}')
i=find('^.SUFFIXES: .def'); g(i,L[i-1])
i=find('^.def.o:'); g(i,'.def.o:'); g(i+2,'	./mkbuiltins -D $(srcdir) $<' if 0 else '	./$(MKBUILTINS) $(DIRECTDEFINE) $<'); g(i+3,'	$(CC) -c $(CCFLAGS) $*.c')
g(find('^MKBUILTINS'),'MKBUILTINS = mkbuiltins'); g(find('^DIRECTDEFINE'),'DIRECTDEFINE = -D $(srcdir)')
i=find('^.c.o:'); g(i,'.c.o:'); g(i+2,'	$(CC) -c $(CCFLAGS) $<')
i=find('^DEFSRC'); j=i
import os
while L[j-1].endswith('\\'): j+=1
lst(i,j,'DEFSRC','.',lambda x: os.path.exists('builtins/'+x.split('/')[-1]))
for n,t in out[:]: pass
i=find('^OFILES'); j=i
while L[j-1].endswith('\\'): j+=1
first=True
for q in range(i,j+1):
    t=[x for x in re.findall(r'\w+\.o\b',L[q-1]) if 'builtins/'+x[:-1]+'c' in srcs]
    if t: g(q,('OFILES = ' if q==i else '	')+' '.join(t)+(' \\' if q<j else ''))
i=find('^targets:'); g(i,'targets: libbuiltins.a')
i=find('^libbuiltins.a:'); g(i,'libbuiltins.a: $(MKBUILTINS) $(OFILES)'); g(i+2,'	$(AR) $(ARFLAGS) $@ $(OFILES)')
i=find('^builtext.h builtins.c:'); g(i,'builtext.h builtins.c: $(MKBUILTINS)')
i=find('externfile ..NEW_BUILTEXT',i); g(i,'	./$(MKBUILTINS) -externfile builtext.h \\' if 0 else '	./$(MKBUILTINS) -externfile $$NEW_BUILTEXT \\'); g(i+2,'	    -structfile $$NEW_BUILTINS \\'); g(i+3,'	    -noproduction $(DIRECTDEFINE) $(DEFSRC) ; \\')
k=find('NEW_BUILTEXT=builtext-',i-4); g(k,'	NEW_BUILTEXT=builtext.h NEW_BUILTINS=builtins.c ; \\')
out=[(n,t.rstrip('; \\') if 'noproduction' in t else t) for n,t in out]
i=find(r'^mkbuiltins\$'); g(i,'mkbuiltins: mkbuiltins.o'); g(i+1,'	$(CC) -o $(MKBUILTINS) mkbuiltins.o')
out.sort(key=lambda x:x[0])
open('builtins/Makefile','w').write('\n'.join(t for n,t in out if t.strip())+'\n')
