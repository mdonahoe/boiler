import re,subprocess,glob,sys
sys.path.insert(0,'..'); import cov
o=open('.o/lderr').read()
names={}
for s,ob in re.findall(r"removing unused section '\.text\.([\w]+)' in file '\.o/(.*?)\.o'",o): names.setdefault(ob,set()).add(s)
tot=0
def do(ob):
    f=ob.replace('_','/',1) if ob.startswith('builtins_') else re.sub(r'^lib_(\w+?)_',r'lib/\1/',ob)
    if f=='y.tab.c': f='parse.y'
    if f.startswith('builtins/'):
        import os
        if os.path.exists(f[:-1]+'def'): f=f[:-1]+'def'
    try: src=open(f,encoding='latin-1').read()
    except OSError: return 0
    L=src.split('\n'); n=0
    for nm in names[ob]:
        for i,l in enumerate(L):
            if re.match(re.escape(nm)+r' ?\(',l):
                j=i
                while j<len(L) and L[j].strip()!='{' and not L[j].rstrip().endswith(';') and j<i+12: j+=1
                if j>=len(L) or L[j]!='{':
                    continue
                k=j
                while k<len(L) and not L[k].startswith('}'): k+=1
                a=i
                if L[i-1].strip() and re.match(r'[A-Za-z_][\w \*]*$',L[i-1]): a=i-1
                del L[a:k+1]; n+=1; break
    if n:
        open(f,'w',encoding='latin-1').write('\n'.join(L))
        e=cov.comp(f)
        if e: open(f,'w',encoding='latin-1').write(src); print('rev',f,e[:200]); return 0
    return n
if __name__=='__main__': print(sum(map(do,sorted(names))))
