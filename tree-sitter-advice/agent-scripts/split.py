import struct,subprocess,time,os
b=open('all.bin','rb').read();p=0;R=[]
while p<len(b):
    a=p;s=[]
    for _ in range(3): l,=struct.unpack_from('<I',b,p); s.append(b[p+4:p+3+l]); p+=4+l
    rc,n=struct.unpack_from('<iI',b,p); p+=8+n; rec=b[a:p]
    t=time.time(); subprocess.run([os.getcwd()+'/orig',s[1],s[2]],cwd=s[0],stdout=-3,stderr=-3); R.append((time.time()-t,rec,s[1],s[2],s[0]))
R.sort(key=lambda r:r[0])
print(len(R),sum(r[0] for r in R),R[len(R)//2][0],[(round(r[0],3),r[2],r[3][:40]) for r in R[-12:]])
import random
fast=[r for r in R if r[0]<.006]; slow=[r for r in R if r[0]>=.006]
print(len(fast),len(slow))
random.seed(1)
# fail-fast: rich outputs first
fast.sort(key=lambda r:(-min(len(r[1]),3000)+random.random()*3000))
mid=[r for r in slow if r[0]<.03][:6]
open('fast.bin','wb').write(b''.join(r[1] for r in fast+mid)); open('slow.bin','wb').write(b''.join(r[1] for r in slow))
