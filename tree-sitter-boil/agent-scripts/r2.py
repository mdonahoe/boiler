import re
T='/tmp/claude-0/s/458575124780/scratchpad/k/tree-sitter-boil/'
W=T+'workspace/lib/src/'
def rd(f):return open(W+f).read()
def wr(f,s):open(W+f,'w').write(s)
O=lambda f:open(T+'tools/orig/lib/src/'+f).read().split('\n')
def ins(s,anchor,txt,after=True,frm=None):
    i=s.find(anchor, s.find(frm) if frm else 0)
    if i<0: print('NO',anchor[:60]);return s
    return s[:i+len(anchor)]+txt+s[i+len(anchor):] if after else s[:i]+txt+s[i:]
p=rd('parser.c')
p=p.replace('      parent.ptr->fragile_left = true;\n      parent.ptr->fragile_right = true;\n','')
p=re.sub(r'( *if \(allow_node_reuse\) \{\n)? *lookahead = ts_parser__reuse_node\(\n.*\n *\);\n( *\}\n)?','',p)
o=O('parser.c')
cmpb='\n'.join(l for l in o[865:878] if 'LOG(' not in l and l.strip()!='break;')+'\n'
p=ins(p,'  if (ts_subtree_error_cost(left) > 0) return true;\n',cmpb)
wr('parser.c',p)
o=O('subtree.c'); s=rd('subtree.c')
s=ins(s,'Subtree ts_subtree_last_external_token(',('\n'.join(o[595:623])+'\n\n'),False)
wr('subtree.c',s)
h=rd('subtree.h'); d=[l for l in O('subtree.h') if l.startswith('int ts_subtree_compare')][0]
h=ins(h,'Subtree ts_subtree_last_external_token(Subtree tree);',d+'\n',False); wr('subtree.h',h)
o=O('query.c');q=rd('query.c')
def has(a,b):print(a,'\n'.join(o[a-1:b]))
has(2540,2552);has(2576,2587);has(2526,2534)
q0=q
i=q.find('ts_language_field_id_for_name(',q.find('ts_query__parse_pattern'))
print('----CUR');print(q[i-300:i+900])
i=q.find('last_child_step');print(q[i-500:i+1500])
i=q.find('// Ensure that'); 
i=q.find('subgraphs = array_new'); print(q[i-1500:i+100])
