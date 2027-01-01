# collect coverage for cwd
rm -f .o/*; sh ../build2.sh bashcov -O0 --coverage; grep error: .o/err|head
python3 ../run.py $PWD/bashcov .. 3; python3 ../run.py $PWD/bashcov ../big 5
ls .o/*.gcda | xargs -n200 gcov -t --json-format 2>/dev/null > ../cov.raw
python3 - <<'P'
import json,os
c={}
for l in open('../cov.raw'):
    if not l.startswith('{'): continue
    try: j=json.loads(l)
    except Exception as e: print('bad json'); continue
    for f in j['files']:
        n=os.path.normpath(f['file'])
        if not os.path.exists(n) and os.path.exists('builtins/'+n): n='builtins/'+n
        elif n.endswith('.def') and not n.startswith('builtins/'): n='builtins/'+n
        if n.startswith('/') or n in('y.tab.c','syntax.c'): continue
        d=c.setdefault(n,{})
        for x in f['lines']: k=str(x['line_number']); d[k]=d.get(k,0)+x['count']
json.dump(c,open('../cov.json','w')); print({k:(sum(1 for v in d.values() if v),len(d)) for k,d in c.items()})
P
