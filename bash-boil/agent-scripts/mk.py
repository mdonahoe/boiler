import re
RMB="alias bind caller complete enable fc fg_bg getopts hash help history jobs mapfile pushd suspend times ulimit".split()
RMO="bashline bashhist pcomplete pcomplib bracecomp braces alias array arrayfunc assoc".split()
s=open('Makefile').read()
for v in "READLINE HISTORY TERMCAP MALLOC INTL".split():
    for k in "LIB DEP LDFLAGS SOURCE".split():
        s=re.sub(r'(?m)^(?P<a>(LIBRARIES|LIBDEP|LIBRARY_LDFLAGS|LIBRARY_SOURCE)\b|[ \t]).*$',lambda m:m.group(0).replace('$(%s_%s)'%(v,k),''),s)
s=re.sub(r' ?\$\(ARRAY_O\)','',s)
def cont(s,names,fn):
    out=[];on=False
    for l in s.split('\n'):
        if re.match(r'(%s)\s*='%'|'.join(names),l): on=True
        if on:
            n=fn(l); on=l.endswith('\\'); l=n
        out.append(l)
    return '\n'.join(out)
def f(l):
    for b in RMB: l=re.sub(r'(?<=\s)(\$[({]\w+[)}]/)?%s\.(def|o|c)(?=\s|$)'%b,'',l)
    return l
def g(l):
    for b in RMO: l=re.sub(r'(?<=\s)%s\.o(?=\s|$)'%b,'',l)
    return l
s=cont(s,['BUILTIN_DEFS','BUILTIN_OBJS'],f); s=cont(s,['OBJECTS'],g)
open('Makefile','w').write(s)
p='builtins/Makefile';s=open(p).read(); s=cont(s,['DEFSRC','OFILES'],f); open(p,'w').write(s)
