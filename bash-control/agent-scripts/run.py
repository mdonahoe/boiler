# run.py program dir : compare
import sys; sys.path.insert(0,'/tmp/claude-0/s/458575124780/scratchpad/k/bash-control/tools')
import check,cases
n,f=check.compare(cases,sys.argv[1],sys.argv[2])
for a in f[:int(sys.argv[3]) if len(sys.argv)>3 else 6]: print(a[0],check.difference(a[1],a[2]))
print(n,'cases',len(f),'fail')
