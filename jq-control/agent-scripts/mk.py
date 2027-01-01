import sys,os,json,subprocess,random
T=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,T); import cases
os.makedirs(T+'/extra',exist_ok=True); os.makedirs(T+'/extraexp',exist_ok=True)
R=random.Random; cases.random.Random=lambda s:R(99)
k=0
for n,d in list(cases.cases('check'))[104:]:
    k+=1; os.makedirs(f'{T}/extra/{k}',exist_ok=True); open(f'{T}/extra/{k}/input','wb').write(d)
    r=subprocess.run([T+'/jqref','.'],input=d,capture_output=True); json.dump([r.returncode,r.stdout.decode('latin-1'),r.stderr.decode('latin-1')],open(f'{T}/extraexp/{k}.json','w'))
