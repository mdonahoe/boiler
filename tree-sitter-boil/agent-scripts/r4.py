exec(open('/tmp/claude-0/s/458575124780/scratchpad/k/tree-sitter-boil/tools/r2.py').read().split("p=rd('parser.c')")[0])
o='\n'.join(O('query.c'));q=rd('query.c')
def fn(s,name):
    m=re.search(r'^(static |inline )*[\w \*]+\b'+name+r'\([^;{]*\) \{\n.*?^\}\n',s,re.S|re.M);return m
def strip(s):
    s=re.sub(r'^ *LOG\((?:[^;]|;(?!\n))*?\);\n','',s,flags=re.M)
    s=re.sub(r'^ *#ifdef DEBUG_ANALYZE_QUERY.*?#endif\n','',s,flags=re.M|re.S)
    return s
for n in ['ts_query_cursor__should_descend','ts_query_cursor__copy_state','ts_query_cursor__prepare_to_capture','ts_query_cursor__capture']:
    a=fn(o,n);b=fn(q,n)
    if not a or not b: print('NO',n,bool(a),bool(b));continue
    q=q.replace(b.group(0),strip(a.group(0)))
# keep the prepare fallback only if needed
ol=O('query.c')
blk='\n'.join(ol[1516:1551])+'\n'
i=q.find('        array_push(&parent_step_indices, i);\n')
q=q[:i]+'        array_push(&parent_step_indices, i);\n'+blk+q[i+len('        array_push(&parent_step_indices, i);\n'):]
q=q.replace('  array_delete(&parent_step_indices);\n','supertype_cleanup:\n  array_delete(&parent_step_indices);\n')
wr('query.c',q)
print('\n'.join(ol[1510:1518]), '\n----\n', '\n'.join(ol[1548:1556]))
