import re,sys,subprocess,os
gen=('builtext.h','version.h','lsignames.h','pathnames.h','pipesize.h','signames.h','syntax.c','y.tab.h')
tracked=set(subprocess.check_output(['git','ls-files'],text=True).split())
for p in ['Makefile']:
    s=open(p).read()
    s=re.sub(r'(?m)^(\.build:\s*)\$\(SOURCES\) ',r'\1',s)
    L=s.split('\n'); out=[]; i=0
    while i<len(L):
        l=L[i]
        m=re.match(r'([^\s:#=][^:#=]*\.o)\s*:(?!=)(.*)$',l)
        if m and '%' not in l:
            j=i; 
            while L[j].endswith('\\'): j+=1
            block=L[i:j+1]
            new=[]
            for k,b in enumerate(block):
                if k==0: head,rest=m.group(1)+':',m.group(2)
                else: head,rest='\t',b
                toks=[t for t in re.findall(r'\S+',rest) if t!='\\']
                keep=[t for t in toks if not (t.endswith('.h') or t in('${LIBINTL_H}','${BASHINCFILES}')) or os.path.basename(t).split('/')[-1] in gen]
                new.append((head,keep,b.endswith('\\')))
            recipe = j+1<len(L) and L[j+1].startswith('\t')
            if any(k for h,k,c in new) or recipe:
                for h,k,c in new: out.append(h+' '+' '.join(k)+(' \\' if c else ''))
            i=j+1; continue
        out.append(l); i+=1
    open(p,'w').write('\n'.join(out))
s=open('Makefile').read()
s=re.sub(r'(?m)^\$\(DEFDIR\)/\w+\.o: (pathnames\.h|\$\(DEFSRC\)/\w+\.def|\$\{STDCKDINT_H\})\n','',s)
s=re.sub(r'(?m)^(alias|bashline|bashhist|pcomplete|pcomplib|bracecomp|braces|array|arrayfunc|assoc|nojobs)\.o: .*\n','',s)
s=re.sub(r'(?m)^((?!SOURCES)[^\n=]*:.*?) ?\$\(SOURCES\)',r'\1',s)
open('Makefile','w').write(s)
