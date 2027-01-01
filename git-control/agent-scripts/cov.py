import sys,os,json,subprocess,glob,concurrent.futures as cf
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)));from clib import *
def counts():
    g=[x for x in subprocess.check_output(['find','.bc','-name','*.gcno'],text=True).split()]
    C={}
    def one(x):
        r=subprocess.run(['gcov','--json-format','--stdout',x],capture_output=True,text=True).stdout
        return [json.loads(l) for l in r.splitlines() if l.startswith('{')]
    with cf.ThreadPoolExecutor(4) as ex:
        for js in ex.map(one,g):
            for j in js:
                for f in j['files']:
                    d=C.setdefault(os.path.normpath(f['file']),{})
                    for l in f['lines']: d[l['line_number']]=d.get(l['line_number'],0)+l['count']
    return C
def impure(t,a,b):
    for i in range(a,b+1):
        x=t[i]
        if x[1] in('=','++','--','+=','-=','|=','&='): return True
        if x[1]=='(' and i>a and t[i-1][0]=='id' and t[i-1][1] not in PURE: return True
    return False
PURE={'sizeof','strlen','strcmp','starts_with','ends_with','strchr','isspace','isdigit','memcmp','getenv','oideq','is_null_oid','S_ISDIR','S_ISREG','S_ISLNK','S_ISGITLINK','unlikely','likely','trace_want','trace2_is_enabled','file_exists','is_dir_sep','git_env_bool','want_color','hasheq','oidcmp','strcasecmp','skip_prefix_mem','is_absolute_path','ARRAY_SIZE','revs','strncmp','is_directory','MSB','isatty','has_dos_drive_prefix','git_env_ulong','hashcmp','strstr','strrchr'}
def strip(f,C,entry=True):
    s=open(f,encoding='latin-1').read();L=C.get(f,{})
    nl=[0];
    for i,c in enumerate(s):
        if c=='\n': nl.append(i+1)
    import bisect
    ln=lambda p:bisect.bisect_right(nl,p)
    cuts=[]
    for it in items(s):
        if it[0]!='func': continue
        t=it[4];m=match(t);a,b=it[5]
        try: body=stmts(t,m,a+1,b)
        except Exception as e: print('parse',f,it[1],repr(e));continue
        def cnt(x):
            "max count over the statement's lines; None if it has no code"
            v=[L[l] for l in range(ln(t[x.a][2]),ln(t[x.b][3]-1)+1) if l in L]
            return max(v) if v else None
        gotos={t[i+1][1] for i in range(a,b) if t[i][1]=='goto'}
        fcount=[L[l] for l in range(ln(t[a][2]),ln(t[b][3])+1) if l in L]
        if fcount and max(fcount)==0:
            if b>a+1: cuts.append((t[a+1][2],t[b-1][3]))
            continue
        def rm(i,j): cuts.append((t[i][2],t[j][3]))
        def dead(x): return x.k not in('dir','label','case') and cnt(x)==0
        def semi(x):
            "reduce a statement to ;"
            if x.k=='empty': return
            for q in range(x.b,x.a-1,-1):
                if t[q][1]==';':
                    if q>x.a: rm(x.a,q-1)
                    if q<x.b: rm(q+1,x.b)
                    return
        def haslabel(x):
            return any(t[i][0]=='id' and t[i+1][1]==':' and t[i][1] in gotos and t[i-1][1]!='?' for i in range(x.a,x.b))
        def lst(ks,sw=False):
            i=0
            if sw:
                # drop case groups never run
                while i<len(ks):
                    if ks[i].k!='case': go(ks[i],True);i+=1;continue
                    j=i
                    while j<len(ks) and ks[j].k=='case': j+=1
                    e=j
                    while e<len(ks) and ks[e].k!='case': e+=1
                    grp=ks[j:e]
                    cs=[cnt(x) for x in grp if cnt(x) is not None]
                    if grp and cs and max(cs)==0 and not any(haslabel(x) for x in grp): rm(ks[i].a,grp[-1].b)
                    else:
                        for x in grp: go(x,True)
                    i=e
                return
            for n,x in enumerate(ks): go(x,True)
        def go(x,inlist=False):
            if x.k=='block': lst(x.kids);return
            if dead(x) and not haslabel(x):
                if x.k=='decl':
                    return
                (rm(x.a,x.b) if inlist else semi(x));return
            if x.k=='if':
                th,el=x.then,x.els
                dt=dead(th) and not haslabel(th);de=el and dead(el) and not haslabel(el)
                imp=impure(t,*x.cond)
                if dt and (not el or de):
                    if not imp and inlist: rm(x.a,x.b)
                    elif not imp: semi(x)
                    else:
                        if el: rm(th.b+1,el.b)
                        semi(th)
                elif dt:
                    if not imp: rm(x.a,el.a-1)
                    else: semi(th)
                    go(el,inlist and not imp)
                elif de:
                    rm(th.b+1,el.b);go(th)
                else:
                    go(th)
                    if el: go(el)
                return
            if x.k in('while','for','loop'):
                if dead(x.body):
                    if inlist and x.k!='while' or not impure(t,*x.cond) and inlist: rm(x.a,x.b)
                    else: semi(x.body)
                    return
                go(x.body);return
            if x.k=='switch':
                if x.body.k=='block': lst(x.body.kids,True)
                return
            if x.k=='do': go(x.body)
        lst(body)
    if cuts: open(f,'w',encoding='latin-1').write(cut(s,cuts))
if __name__=='__main__':
    C=counts()
    for f in C:
        if os.path.exists(f) and not f.startswith('/') and not f.startswith('..') and f!='command-list.h': strip(f,C)
