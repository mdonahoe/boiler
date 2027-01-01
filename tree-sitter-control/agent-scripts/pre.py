import re,os,subprocess,glob,sys
files=subprocess.check_output("git ls-files lib",shell=True,text=True).split()
files=[f for f in files if os.path.exists(f)]
# conditional resolution
T='../tools/mark';os.system(f'rm -rf {T};mkdir -p {T};cp -r lib {T}/')
for f in files:
    L=open(f).read().split('\n');o=[];cont=False
    for i,l in enumerate(L):
        o.append(l)
        if re.match(r'\s*#\s*(if|ifdef|ifndef|elif|else)\b',l) and not l.endswith('\\'):
            o.append(f'__MARK_{files.index(f)}_{i}__')
    open(f'{T}/{f}','w').write('\n'.join(o))
out=subprocess.run(f'gcc -E -I{T}/lib/include -I{T}/lib/src {T}/lib/src/lib.c',shell=True,capture_output=True,text=True)
print(out.stderr[:900])
act={(int(a),int(b)) for a,b in re.findall(r'__MARK_(\d+)_(\d+)__',out.stdout)}
for fi,f in enumerate(files):
    if not any(a==fi for a,b in act) and not f.endswith('.c'): print('unused?',f)
    L=open(f).read().split('\n');out_=[];st=[]
    for i,l in enumerate(L):
        m=re.match(r'\s*#\s*(if|ifdef|ifndef|elif|else|endif)\b',l)
        if m:
            k=m[1]
            if k in('if','ifdef','ifndef'):
                guard= k=='ifndef' and not st and re.match(r'\s*#\s*define\s+'+re.escape(l.split()[1])+r'\b',L[i+1])
                st.append([guard,(fi,i) in act])
                if guard: out_.append(l)
            elif k in('elif','else'): st[-1][1]=(fi,i) in act
            else:
                g=st.pop()
                if g[0]: out_.append(l)
            continue
        if all(a for g,a in st): out_.append(l)
    open(f,'w').write('\n'.join(out_))
