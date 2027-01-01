import sys; sys.path.insert(0,'.')
import check,cases,random,os
EX=open('extra.txt').read().split('\n%%\n')
def gen(kind):
    for i,s in enumerate(EX):
        yield f'x{i}',('-c',s)
    for k in cases.FIXED:
        pass
    rng=random.Random(777)
    for i in range(2500):
        yield f'r{i}',(rng.choice(['-c','file']),cases.Script(rng).script())
class C: pass
c=C(); c.cases=gen; c.write=cases.write; c.command=cases.command; c.COPY=True; c.MESSAGES='any'
print(len(EX),check.prepare(c,'x',os.path.abspath('origbash'),os.path.abspath('big')))
