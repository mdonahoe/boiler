import re
def cut(f,a,b,inc=True):
    s=open(f).read(); i=s.index(a); j=s.index(b,i); s=s[:i]+s[j+(len(b) if inc else 0):]; open(f,'w').write(s)
def rep(f,a,b,n=1):
    s=open(f).read(); assert a in s,(f,a); open(f,'w').write(s.replace(a,b) if n==0 else s.replace(a,b,n))
U='src/util.c'
s=open(U).read()
i=s.index('/*-'); 
i=s.index('#ifdef HAVE_ALLOCA_H'); j=s.index('#include "util.h"')
s=s[:i]+s[j:]
i=s.index('jv expand_path(jv path)'); j=s.index('struct jq_util_input_state {')
s=s[:i]+s[j:]
i=s.index('static void fprinter'); j=s.index('jq_util_input_state *jq_util_input_init(')
s=s[:i]+s[j:]
open(U,'w').write(s)
cut(U,'jv jq_util_input_next_input_cb(','// Blocks to read one',False)
cut(U,'void jq_util_input_free','static int jq_util_input_read_more',False)
i=s.index('jq_util_input_init(')
