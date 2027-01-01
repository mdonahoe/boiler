import sys,glob,os
O=os.path.dirname(os.path.abspath(__file__))+'/.original/'
def sub(a,b):
    it=iter(a); return all(c in it for c in b)
pats=[p.replace(' ','') for p in sys.argv[2:]]
for f in glob.glob(O+sys.argv[1],recursive=True):
    if not os.path.isfile(f): continue
    for n,l in enumerate(open(f,encoding='latin-1'),1):
        for p in pats:
            if sub(''.join(l.split()),p): print(f[len(O):],n,p,'<=',l.strip()[:170])
