import sys,os
H=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,H)
import check,cases
def test(prog,stop=True):
    return check.compare(cases,os.path.abspath(prog),H,stop)
if __name__=='__main__':
    n,f=test(sys.argv[1],False);print(n-len(f),'of',n,[x[0] for x in f][:20]);
    if f: print(check.difference(f[0][1],f[0][2]))
    sys.exit(bool(f))
