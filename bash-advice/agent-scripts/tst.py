import sys,os,json
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import check,cases
def test(d,stop=False):
    import resource
    return check.compare(cases,os.path.join(os.path.abspath(d),"bash"),check.HERE,stop)
if __name__=="__main__":
    n,f=test(sys.argv[1])
    for x in f[:12]: print(x[0],check.difference(x[1],x[2]))
    print(n-len(f),"of",n)
