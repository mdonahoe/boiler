import re,os,subprocess
fs=[f for f in subprocess.check_output(['git','ls-files'],text=True).split('\n') if f.endswith(('.c','.h')) and os.path.exists(f)]
S=set(fs)|{'version-def.h','command-list.h'}
for f in fs:
    s=open(f,encoding='latin-1').read()
    def r(m):
        q=m.group(1)
        return m.group(0) if any(os.path.normpath(x) in S for x in(q,os.path.join(os.path.dirname(f),q))) else ''
    n=re.sub(r'^[ \t]*#[ \t]*include[ \t]*"([^"]+)"[^\n]*',r,s,flags=re.M)
    if n!=s: open(f,'w',encoding='latin-1').write(n)
