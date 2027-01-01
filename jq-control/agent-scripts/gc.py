import re,collections
d=collections.defaultdict(set)
for l in open('../tools/gc.txt',errors='replace'):
    m=re.search(r"section '\.text\.(?:unlikely\.)?([\w]+)' in file '(.*?)\.o'",l)
    if m: d[m[2]+'.c'].add(m[1])
for f,names in d.items():
    L=open(f,encoding='latin-1').read().split('\n'); i=0
    # find function spans: closing line starts with optional space + }
    dele=set()
    for i,l in enumerate(L):
        m=re.match(r'^[A-Za-z_].*?\b(\w+) ?\(',l) 
        if not m or m[1] not in names or l.startswith('#') : continue
        j=i; 
        while j<len(L) and '{' not in L[j] and not L[j].rstrip().endswith(';'): j+=1
        if j>=len(L) or '{' not in L[j]: 
            continue
        s=i
        while s>0 and re.match(r'^ ?[A-Za-z_][\w \*]*$',L[s-1]) : s-=1
        depth=0;k=j
        while True:
            t=re.sub(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'','',L[k]); depth+=t.count('{')-t.count('}')
            if depth<=0: break
            k+=1
        dele|=set(range(s,k+1))
    open(f,'w',encoding='latin-1').write('\n'.join(l for i,l in enumerate(L) if i not in dele and l.strip())+'\n')
    print(f,len(L),len(L)-len(dele))
