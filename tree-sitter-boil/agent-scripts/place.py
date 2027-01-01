import re
T='/tmp/claude-0/s/458575124780/scratchpad/k/tree-sitter-boil/'
def mv(f,start,multi):
    p=T+'workspace/'+f;o=open(T+'tools/orig/'+f).read().split('\n');c=open(p).read().split('\n')
    i=next(k for k,l in enumerate(c) if l.startswith(start));j=i+1
    if multi:
        while c[j-1]!='}':j+=1
    b=c[i:j];del c[i:j]
    oi=next(k for k,l in enumerate(o) if l.startswith(start))
    for k in range(oi-1,-1,-1):
        if len(o[k])>12 and o[k] in c and o.count(o[k])==1:
            a=c.index(o[k])+1
            while multi and c[a-1]!='}' and not c[a-1].endswith(';'): a+=1
            c[a:a]=b;print(f,'after',c[a-1]);break
    open(p,'w').write('\n'.join(c))
mv('lib/src/subtree.h','int ts_subtree_compare',False)
mv('lib/src/tree_cursor.h','static inline Subtree ts_tree_cursor_current_sub',True)
