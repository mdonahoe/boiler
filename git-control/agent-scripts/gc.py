# name-based reachability over top-level items
import sys,os,re,subprocess,posixpath
sys.path.insert(0,os.path.dirname(__file__));from clib import *
def run(extra_roots=()):
    files=[f for f in subprocess.check_output(['git','ls-files'],text=True).split('\n') if f.endswith(('.c','.h')) and os.path.exists(f)]
    src={};its=[];byname={}
    for f in files:
        s=src[f]=open(f,encoding='latin-1').read()
        for it in items(s):
            n=len(its);ids=set(re.findall(r'[A-Za-z_]\w*',s[it[2]:it[3]]))
            if it[0]=='dir' and not re.match(r'\s*#\s*(include|define|error)',s[it[2]:it[3]]): extra_roots=(*extra_roots,*ids)
            if it[4]: ids={x[1] for x in it[4] if x[0]=='id'}.union(*(re.findall(r'[A-Za-z_]\w*',x[1]) for x in it[4] if x[0]=='dir'))
            its.append((f,it,ids))
            for x in it[1]: byname.setdefault(x,[]).append(n)
    live=set();seen=set();todo=['main',*extra_roots]
    invs=[n for n,(f,it,_) in enumerate(its) if it[0]=='inv']
    while True:
        while todo:
            x=todo.pop()
            if x in seen: continue
            seen.add(x)
            for n in byname.get(x,()):
                if its[n][1][0]=='inv': continue
                if n not in live: live.add(n);todo+=its[n][2]-seen
        big='\n'.join(seen)
        for n in invs:
            if n in live: continue
            tk=its[n][1][4]
            if its[n][1][4][0][1] in('GIT_PATH_FUNC','REPO_GIT_PATH_FUNC','define_list_config_array','define_list_config_array_extra') :
                ok=any(x in seen for x in its[n][1][1]-{tk[0][1]})
            else:
                arg=next((x[1] for x in tk[2:] if x[0]=='id'),'');ok=any(re.search(r'(^|_)'+re.escape(arg)+r'(_|$)',q) and True for q in seen) if arg else True
            if ok: live.add(n);todo+=its[n][2]-seen
        if not todo: break
    cuts={};keep={}
    for n,(f,it,_) in enumerate(its):
        if it[0]=='dir':
            if re.match(r'\s*#\s*include\s*<',src[f][it[2]:it[3]]) and f.startswith('compat/'): keep[f]=1
            continue
        if n in live and it[0]=='define' and f.endswith('.h') and re.search(r'define\s+\w+\s*$',src[f][it[2]:it[3]]): continue
        if n in live or it[0]=='define' and min(it[1])[0]=='_': keep[f]=1
        elif it[1] or it[0]=='inv': cuts.setdefault(f,[]).append((it[2],it[3]))
        else: keep[f]=1
    ch=True
    while ch:
        ch=False
        for f in files:
            if f in keep or not f.endswith('.h'): continue
            for p in re.findall(r'^[ \t]*#[ \t]*include[ \t]*"([^"]+)"',src[f],flags=re.M):
                if any(posixpath.normpath(q) in keep for q in (posixpath.join(posixpath.dirname(f),p),p)): keep[f]=1;ch=True;break
    for f in cuts:
        # conditionals left empty are cleaned below
        src[f]=cut(src[f],cuts[f])
    dead={f for f in files if f not in keep and not f.endswith('git-compat-util.h')}
    for f in files:
        if f in dead: os.remove(f);continue
        s=src[f]
        def inc(m):
            p=m.group(1);c=[posixpath.normpath(posixpath.join(posixpath.dirname(f),p)),posixpath.normpath(p)]
            hit=[x for x in c if x in src]
            return '' if hit and all(x in dead for x in hit) else m.group(0)
        s=re.sub(r'^[ \t]*#[ \t]*include[ \t]*"([^"]+)"[^\n]*',inc,s,flags=re.M)
        o=None
        while o!=s: o=s;s=re.sub(r'^[ \t]*#[ \t]*if[^\n]*\n\s*#[ \t]*endif[^\n]*\n','\n',s,flags=re.M)
        open(f,'w',encoding='latin-1').write(re.sub(r'\n{3,}','\n\n',s))
    print(len(files)-len(dead),'files')
if __name__=='__main__': run(sys.argv[1:])
