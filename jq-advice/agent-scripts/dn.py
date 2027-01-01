import re
f='vendor/decNumber/decNumber.c'; L=open(f).read().split('\n')
def rng(a,b): return '\n'.join(L[a-1:b])
t='\n'.join(L)
def fn(h):
    i=t.index('\n'+h)+1; j=re.compile(r'\n  \} *(//|/\*) *dec\w+.*\n').search(t,i).end(); return t[i:j]+'\n'
fs=fn('decNumber * decNumberFromString(decNumber *dn, const char chars[],')
z=fn('decNumber * decNumberZero'); ts=fn('static void decToString(const decNumber *dn, char *string')
ts=ts.replace('static void decToString(const decNumber *dn, char *string, Flag eng) {','void decToString(const decNumber *dn, char *string) {')
# eng branch
i=ts.index('    if (eng && (e!=0))'); j=ts.index('    } // need exponent'); ts=ts[:i]+ts[j:]
def cond(s,names):
    return s
def dropif(s):
    # resolve #if DECCHECK / DECSUBSET blocks (false)
    return re.sub(r'^ *#if DEC(CHECK|SUBSET)\n.*?^ *#endif\n','',s,flags=re.S|re.M)
fs,z,ts=map(dropif,(fs,z,ts))
# one digit per unit
fs=re.sub(r'  #if DECDPUN>1\n  Int   cut, out;.*?#endif\n','',fs,flags=re.S)
fs=re.sub(r'    #if DECDPUN>1\n.*?    #else\n    // DECDPUN==1\n(.*?)    #endif\n',r'\1',fs,flags=re.S)
i=fs.index("      // -> start of integer and skip"); j=fs.index('      // something other than 0s')
k=fs.index('      } // last==NULL')
fs=fs[:i]+"      // now either nothing, or nnnn payload, expected\n"+fs[i:j]+'      break;\n'+fs[k:]
open('../tools/fs.txt','w').write(fs); open('../tools/ts.txt','w').write(ts)
