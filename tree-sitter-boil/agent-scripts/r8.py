exec(open('/tmp/claude-0/s/458575124780/scratchpad/k/tree-sitter-boil/tools/r2.py').read().split("p=rd('parser.c')")[0])
o='\n'.join(O('parser.c'));p=rd('parser.c')
m=re.search(r'^    if \(slice_version > MAX_VERSION_COUNT.*?^    \}\n',o,re.S|re.M)
d=[l+'\n' for l in O('parser.c') if 'define MAX_VERSION_COUNT_OVERFLOW' in l or 'MAX_VERSION_COUNT_OVERFLOW =' in l]
b=re.sub(r' *ts_subtree_array_delete.*\n| *LOG.*\n','',m.group(0))
p=ins(p,'    StackVersion slice_version = slice.version - removed_version_count;\n',b)
if 'OVERFLOW' in b and not re.search('MAX_VERSION_COUNT_OVERFLOW =',p): p=re.sub(r'(static const unsigned MAX_VERSION_COUNT = .*\n)',lambda k:k.group(1)+''.join(d),p)
m=re.search(r'^ *while \(ts_stack_version_count\(self->stack\) > array_get\(&pop, 0\).*?\n *\}\n',o,re.S|re.M)
if m:
  p=ins(p,'    StackSliceArray pop = ts_stack_pop_count(self->stack, version, 1);\n',m.group(0))
print(b,m and m.group(0));wr('parser.c',p)
