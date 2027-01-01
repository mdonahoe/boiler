import subprocess,random
random.seed(5)
T=['{'+','.join('"k%d":%d'%(i%n,i) for i in range(n*2))+'}' for n in (7,8,9,20,100)]
T+=['"a\\nb\\u0000\\u007f\\b\\f\\r\\t\\/"','"\\','"a\\','{"a","b"}','{"a"}','{"a":1,2}','1,','[1}','{]','nan1','nan0','nan12','-nan','NaN','[nan10]','{"a":1 "b"}','\xef\xbb"x"','\ufeff[1]','"\\ud83d\\ude00\\uffff"','"\\ud800"','"\\udc00"',':','{:','{"a"::','{1:2}','[,]','[1,]','{"a":1,}','}',']','tru','nul','+1','.5','5.','--1','1e','1e+','0x1','Infinity','-Infinity','inf',"'a'",'snan','[1,2','"\x01"','{','1 2','\x00','1\x002','']
for m in ('1','-1','0','123456789012345678901234567890','0.00001234','9.99','-0','0.0','1'+'0'*50):
  for e in (5,-5,-7,999,-999,999999998,999999999,1000000000,-999999998,-999999999,-1000000000,-1000000005,-1999999997,-1999999999,1999999999,2000000000,-2000000000,4294967296,-4294967297,9999999999999,-9999999999999,'0000000000000000005',852516351,852516353,-1147483647): T.append(f'{m}e{e}')
T+=['['*k+']'*k for k in (256,257,258,10000,10001)]
T+=['"'+'x'*k+'"' for k in (4093,4094,4095,9000)]
T+=[' '*4095+'12 3','1'*5000,'[1]'*2000]
B=[t.encode('utf8' ) if '\xef\xbb'not in t else t.encode('latin1') for t in T]
B+=[bytes([34]+[random.choice([0x41,0xc0,0xc3,0xe2,0x82,0xac,0xed,0xa0,0xf0,0x9f,0x98,0x80,0xf4,0x90,0xff,0xe0]) for _ in range(6)]+[34]) for _ in range(300)]
toks=['{','}','[',']',',',':','"a"','"b"','1','nan','null',' ']
B+=[''.join(random.choice(toks) for _ in range(random.randint(2,9))).encode() for _ in range(900)]
bad=0
def run(b,i): 
    p=subprocess.run([b,'.'],input=i,capture_output=True); return p.stdout,p.stderr,p.returncode
for i in B:
    a,b=run('../tools/ref/jq',i),run('./jq',i)
    if a!=b:
        bad+=1
        if bad<14: print(i[:50],a[0][-50:],a[1][:80],a[2],'|',b[0][-50:],b[1][:60],b[2])
print('bad',bad,len(B))
