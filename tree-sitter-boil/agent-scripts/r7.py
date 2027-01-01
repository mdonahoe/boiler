exec(open('/tmp/claude-0/s/458575124780/scratchpad/k/tree-sitter-boil/tools/r2.py').read().split("p=rd('parser.c')")[0])
q=rd('query.c');o=O('query.c')
q=ins(q,'    if (self->halted) {\n      while (self->states.size > 0) {\n','\n'.join(o[3654:3659])+'\n')
f='static inline bool ts_query_cursor__advance('
q=ins(q,'            if (ts_node_is_null(parent)) {\n',o[3989]+'\n',frm=f)
q=ins(q,'                skipped_wildcard_step->depth > 0\n              );\n','\n'.join([o[4000]]+o[4002:4009])+'\n',frm=f)
wr('query.c',q)
