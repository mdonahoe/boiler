import glob,re
O=open('/tmp/claude-0/s/458575124780/scratchpad/k/git-control/tools/Mk.orig').read().split('\n')
out=[]
def sub(a,b):
    it=iter(b);return all(c in it for c in ''.join(a.split()))
pos=0
def add(line,pat):
    global pos
    for i in range(pos,len(O)):
        if re.search(pat,O[i]) and sub(line,O[i]): out.append(line);pos=i+1;return
    raise SystemExit('no source for '+line+' after '+str(pos))
objs=[x[:-2]+'.o' for x in glob.glob('*/*.c')+glob.glob('*/*/*.c')]
order=[]
for o in objs:
    for i,l in enumerate(O):
        if re.search(r'(LIB|BUILTIN|COMPAT)_OBJS \+= (.* )?'+re.escape(o)+'$',l): order.append((i,o,l));break
    else:
        print('noline',o)
add('A = .',r'^BASIC_CFLAGS = -I')
add('-include config.mak',r'^-include config.mak$')
ent=[(i,('LI_OBJS += ' if 'LIB' in l else 'LI_OBJS += ')+o) for i,o,l in order]
def at(t,p): 
    for i,l in enumerate(O):
        if i>1040 and re.search(p,l) and sub(t,l): ent.append((i,t));return
    print('no',t)
at('CFLAGS += -I$(A)',r'-I\$.ZLIB_PATH')
at('LIBS += -lz',r'-lz$')
at('CFLAGS += \\',r'^\s*BASIC_CFLAGS \+= \\$')
at('-DSHA1DC_CUSTOM_INCLUDE_SHA1_C="\\"git-compat-util.h\\"" \\','_SHA1_C=')
at('-DSHA1DC_CUSTOM_INCLUDE_UBC_CHECK_C="\\"git-compat-util.h\\"" -I.' if 0 else '-DSHA1DC_CUSTOM_INCLUDE_UBC_CHECK_C="\\"git-compat-util.h\\""','UBC_CHECK_C=')
for i,t in sorted(ent): out.append(t)
out+=['git: $(LI_OBJS)','\t$(CC) $(CFLAGS) -o $@ $(L) \\','\t\t$^ $(LIBS)','L = $(wildcard *.c)']
open('Makefile','w').write('\n'.join(out)+'\n')
