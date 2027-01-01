import re
for p in ['Makefile','builtins/Makefile','lib/sh/Makefile','lib/glob/Makefile','lib/tilde/Makefile']:
    L=open(p).read().split('\n')
    while True:
        # parse logical items
        items=[];i=0
        while i<len(L):
            j=i
            while L[j].endswith('\\') and j+1<len(L) : j+=1
            items.append(L[i:j+1]); i=j+1
        txt='\n'.join(l for l in L if not l.startswith('#'))
        # rules: group
        out=[];i=0;changed=False
        want={'targets','bash','all','libbuiltins.a','libsh.a','libglob.a','libtilde.a','mkbuiltins','.build','builtext.h'}
        while i<len(items):
            b=items[i]; l=b[0]
            m=re.match(r'([A-Za-z_]\w*)\s*[+:]?=',l)
            if m:
                v=m.group(1)
                if not re.search(r'\$[({]%s[)}:]'%v,txt) and v not in('SHELL','MAKEFLAGS'):
                    changed=True; i+=1; continue
            m=re.match(r'([a-zA-Z][\w \-]*?)\s*::?(?!=)\s*(.*)$',l)
            if m and not any(w in want for w in m.group(1).split()) :
                names=m.group(1).split()
                # unused phony target?
                used=False
                for n in names:
                    for k,o in enumerate(items):
                        if k==i or o[0].startswith('#'): continue
                        t='\n'.join(o)
                        if k!=i and re.search(r'(?<![\w.\-/])%s(?![\w\-./])'%re.escape(n),t.split(':',1)[1] if re.match(r'%s\b'%re.escape(n),t) and ':' in t else t) and not t.startswith('.PHONY'): used=True
                if not used and all('.' not in n for n in names):
                    i+=1
                    while i<len(items) and items[i][0].startswith('\t'): i+=1
                    changed=True; continue
            out.extend(b); i+=1
        L=out
        if not changed: break
    open(p,'w').write('\n'.join(L))
