import sys,os,subprocess
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)));from clib import *
fs=[f for f in subprocess.check_output(['git','ls-files'],text=True).split('\n') if f.endswith(('.c','.h')) and os.path.exists(f)]
S={f:open(f,encoding='latin-1').read() for f in fs};E=set();N=set()
for f in fs:
    for it in items(S[f]):
        if it[0]=='func': (E if it[5][1]==it[5][0]+1 else N).update(it[1])
E-=N
for f in fs:
    cuts=[]
    for it in items(S[f]):
        if it[0]!='func': continue
        t=it[4];m=match(t)
        for i in range(it[5][0]+1,it[5][1]):
            if t[i][1] in E and t[i+1][1]=='(' and t[i-1][1] in(';','{','}') and t[m[i+1]+1][1]==';': cuts.append((t[i][2],t[m[i+1]+1][3]))
    if cuts: open(f,'w',encoding='latin-1').write(cut(S[f],cuts))
