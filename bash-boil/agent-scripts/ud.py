import re,subprocess
OFF=set("ALIAS PUSHD_AND_POPD BRACE_EXPANSION READLINE BANG_HISTORY HISTORY HELP_BUILTIN RESTRICTED_SHELL PROCESS_SUBSTITUTION PROMPT_STRING_DECODE SELECT_COMMAND COMMAND_TIMING ARRAY_VARS EXTENDED_GLOB COND_COMMAND COND_REGEXP COPROCESS_SUPPORT NETWORK_REDIRECTIONS PROGRAMMABLE_COMPLETION DEBUGGER CASEMOD_ATTRS CASEMOD_EXPANSIONS FUNCTION_IMPORT".split())
for f in subprocess.check_output(['git','ls-files','*.c','*.h','*.def'],text=True).split():
    if f.startswith('config'): continue
    L=open(f,encoding='latin1').read().split('\n');out=[];st=[]
    for l in L:
        live=all(x[1] for x in st)
        if re.match(r'\s*#\s*if',l):
            m=re.match(r'\s*#\s*(?:if\s+(!?)\s*defined\s*\(?\s*(\w+)\s*\)?|if(n?)def\s+(\w+))\s*(/\*.*\*/\s*)?$',l)
            n=m and (m.group(2) or m.group(4))
            if n in OFF: st.append([True,bool(m.group(1) or m.group(3))]); continue
            st.append([False,True])
        elif re.match(r'\s*#\s*el',l) and st and st[-1][0]:
            if 'elif' in l: raise SystemExit(f+l)
            st[-1][1]^=True; continue
        elif re.match(r'\s*#\s*endif',l):
            if st.pop()[0]: continue
        if all(x[1] for x in st): out.append(l)
    if out!=L: open(f,'w',encoding='latin1').write('\n'.join(out))
