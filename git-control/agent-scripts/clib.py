import re,os
TOK=re.compile(r'(?P<ws>\s+|\\\n)|(?P<com>/\*.*?\*/|//[^\n]*)|(?P<str>L?"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\')|(?P<id>[A-Za-z_]\w*)|(?P<num>\.?\d[\w.]*)|(?P<p>->|\+\+|--|<<=|>>=|[-+*/%&|^=!<>]=|&&|\|\||<<|>>|\#\#|\.\.\.|.)',re.S)
DIR=re.compile(r'[ \t]*#(?:/\*.*?\*/|\\\n|[^\n])*',re.S)
def lex(s,a=0,b=None):
    "tokens: (kind,text,start,end); directives are one token of kind 'dir'"
    b=len(s) if b is None else b
    out=[];i=a;bol=True
    while i<b:
        if bol:
            m=DIR.match(s,i,b)
            if m:
                out.append(('dir',m.group(),m.start(),m.end()));i=m.end();bol=False;continue
        m=TOK.match(s,i,b);k=m.lastgroup
        if k=='ws': bol='\n' in m.group() or bol
        elif k=='com': pass
        else: out.append((k,m.group(),i,m.end()));bol=False
        i=m.end()
    return out
OPEN={'(':')','[':']','{':'}'}
def match(t):
    st=[];m={}
    for i,x in enumerate(t):
        if x[0]=='p':
            if x[1] in '([{': st.append(i)
            elif x[1] in ')]}' and st: j=st.pop();m[j]=i;m[i]=j
    return m
def items(s):
    "top-level items: (kind,names,start,end,toks,bodyrange)"
    t=lex(s);m=match(t);out=[];i=0;n=len(t)
    while i<n:
        if t[i][0]=='dir':
            d=t[i][1];g=re.match(r'\s*#\s*define\s+(\w+)',d)
            out.append(('define',{g.group(1)},t[i][2],t[i][3],None,None) if g else ('dir',set(),t[i][2],t[i][3],None,None));i+=1;continue
        j=i;body=None;eq=False
        q=i+(t[i][1]=='static')
        if q+1<n and t[q][0]=='id' and t[q][1].isupper() and t[q+1][1]=='(':
            j=m.get(q+1,q+1)
            if j+1<n and t[j+1][1] not in(';','{') and '\n' in s[t[j][3]:t[j+1][2]]:
                out.append(item(t[i:j+1],None,s));i=j+1;continue
            j=i
        while j<n:
            x=t[j]
            if x[1]==';' : break
            if x[0]=='dir': j-=1;break
            if x[1]=='=' :eq=True
            if x[1]=='{' and not eq and j>i and (t[j-1][1]==')' or (t[j-1][0]=='id' and any(y[1]==')' for y in t[i:j]) and t[i][1]!='typedef' and t[j-2][1] not in('struct','enum','union'))) and not t[i][1] in('typedef',):
                body=(j,m.get(j,j));j=m.get(j,j);break
            if x[1]=='{' and t[i][1]=='extern' and t[i+1][0]=='str':
                break
            if x[1] in OPEN: j=m.get(j,j)
            j+=1
        j=min(j,n-1)
        tk=t[i:j+1];out.append(item(tk,body and (body[0]-i,body[1]-i),s));i=j+1
    return out
ATTR={'__attribute__','PRINTF','__declspec','MAYBE_UNUSED','__nonnull','SCNx'}
def item(tk,body,s):
    a,b=tk[0][2],tk[-1][3]
    names=set();m=match(tk)
    if tk[0][1]=='static' and len(tk)>3 and tk[2][1]=='(' and tk[1][1].isupper(): tk=tk[1:];m=match(tk)
    if tk[0][0]=='id' and len(tk)>1 and tk[1][1]=='(' and (body is None) and m.get(1,0)>=len(tk)-2 :
        return ('inv',{x[1] for x in tk[2:] if x[0]=='id'}|{tk[0][1]},a,b,tk,None)
    i=0;end=body[0] if body else len(tk);fn=False
    td=tk[0][1]=='typedef'
    last=None
    while i<end:
        x=tk[i]
        if x[1] in('__attribute__',) : i=m.get(i+1,i+1)+1;continue
        if x[1] in('struct','union','enum') and i+1<len(tk):
            k=i+1
            while tk[k][1]=='__attribute__': k=m[k+1]+1
            if tk[k][0]=='id':
                if tk[k+1][1] in('{',) or (tk[k+1][1]==';' ): names.add(tk[k][1])
                i=k+1;last=None
            else:i=k
            if tk[i][1]=='{':
                if x[1]=='enum':
                    d=0;exp=True
                    for y in tk[i+1:m[i]]:
                        if y[1] in '([{' :d+=1
                        elif y[1] in ')]}':d-=1
                        elif y[1]==',' and d==0:exp=True;continue
                        elif exp and y[0]=='id':names.add(y[1])
                        exp=False
                i=m[i]+1
            continue
        if x[1]=='(' and last and last.isupper() and m[i]+1<end and (tk[m[i]+1][1]=='*' or tk[m[i]+1][0]=='id' and tk[m[i]+1][1]!='__attribute__' and not tk[m[i]+1][1].isupper()):
            i=m[i]+1;last=None;continue
        if x[1]=='(':
            if i+1<len(tk) and tk[i+1][1]=='*' and last is None or td and tk[i+1][1]=='*':
                for y in tk[i+1:m[i]]:
                    if y[0]=='id': names.add(y[1]);break
                fn=True;last=None
            elif i+1<len(tk) and tk[i+1][1]=='*' and tk[i+2][0]=='id' and tk[i+3][1] in')[':
                names.add(tk[i+2][1]);last=None;fn=True
            elif last and not fn:
                if not body and m[i]==i+2: names.add(tk[i+1][1])
                names.add(last);fn=True;last=None
            i=m[i]+1;continue
        if x[1] in('=',',',';','['):
            if last: names.add(last);last=None
            if x[1]=='[': i=m[i]+1;continue
            if x[1]=='=':
                while i<end and tk[i][1] not in(',',';'):
                    i=m[i]+1 if tk[i][1] in OPEN else i+1
                continue
        if x[0]=='id' and not (fn and not td): last=x[1]
        i+=1
    return ('func' if body else 'decl',names,a,b,tk,body)
# ---- statements
class St: 
    def __init__(s,k,a,b,**kw): s.k=k;s.a=a;s.b=b;s.kids=[];s.__dict__.update(kw)
def stmts(t,m,i,end):
    out=[]
    while i<end:
        x=stmt(t,m,i,end);out.append(x);i=x.b+1
    return out
def stmt(t,m,i,end):
    "token-index ranges, inclusive"
    x=t[i][1]
    if t[i][0]=='dir': return St('dir',i,i)
    if x=='{': return St('block',i,m[i],kids=stmts(t,m,i+1,m[i]))
    if x=='if':
        c=m[i+1];th=stmt(t,m,c+1,end)
        if th.b+1<end and t[th.b+1][1]=='else':
            el=stmt(t,m,th.b+2,end);return St('if',i,el.b,cond=(i+2,c-1),then=th,els=el,kids=[th,el])
        return St('if',i,th.b,cond=(i+2,c-1),then=th,els=None,kids=[th])
    if x in('while','for','switch') or (t[i][0]=='id' and i+1<end and t[i+1][1]=='(' and m[i+1]+1<end and (t[m[i+1]+1][1]=='{' or t[m[i+1]+1][0]=='id')):
        c=m[i+1];b=stmt(t,m,c+1,end);return St(x if x in('while','for','switch') else 'loop',i,b.b,cond=(i+2,c-1),body=b,kids=[b])
    if x=='do':
        b=stmt(t,m,i+1,end);j=b.b+1
        while t[j][1]!=';': j+=1
        return St('do',i,j,body=b,kids=[b])
    if x in('case','default'):
        j=i;q=0
        while t[j][1]!=':' or q:
            if t[j][1]=='?':q+=1
            elif t[j][1]==':':q-=1
            j+=1
        return St('case',i,j)
    if t[i][0]=='id' and i+1<end and t[i+1][1]==':': return St('label',i,i+1)
    j=i
    while j<end and t[j][1]!=';': j=m[j]+1 if t[j][1] in OPEN else j+1
    j=min(j,end-1)
    k='expr'
    if x in('return','goto','break','continue'): k=x
    elif t[i][0]=='id' and j>i and (x in('struct','const','static','enum','union','unsigned','int','char','long','register','extern','void','size_t') or t[i+1][0]=='id' or (t[i+1][1]=='*' and t[i+2][0]=='id' or t[i+1][1]==t[i+2][1]=='*') and '=' not in x): k='decl'
    if x==';': k='empty'
    return St(k,i,j)
def cut(s,ranges):
    "delete char ranges, then blank-only leftovers lines stay blank and get dropped"
    ranges=sorted(ranges);out=[];p=0
    for a,b in ranges:
        if a<p: a=p
        if b<=p: continue
        out.append(s[p:a]);
        # keep newlines so that lines are never joined
        out.append('\n'*s.count('\n',a,b));p=b
    out.append(s[p:]);r=''.join(out)
    r=re.sub(r'[ \t]+\n','\n',r)
    return re.sub(r'\n{3,}','\n\n',r)
