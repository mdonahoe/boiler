# report all lines failing the subset rule, resyncing after each failure
import sys,os
H=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,H)
from subset_rule import _visible_lines,_is_subsequence
for f in sys.argv[1:]:
    o=_visible_lines(open(H+'/.original/'+f,'rb').read()); p=0
    for n,l in _visible_lines(open(f,'rb').read()):
        q=p
        while q<len(o) and not _is_subsequence(o[q][1],l): q+=1
        if q==len(o): print(f,n,'(after',o[p-1][0] if p else 0,')',l)
        else: p=q+1
