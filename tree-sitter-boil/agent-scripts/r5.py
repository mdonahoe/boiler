src=open('/tmp/claude-0/s/458575124780/scratchpad/k/tree-sitter-boil/tools/r4.py').read()
exec(src.split("for n in [")[0])
L=q.split('\n');ix=[i for i,l in enumerate(L) if l=='supertype_cleanup:'];del L[ix[0]];q='\n'.join(L)
f=fn(o,'ts_query_cursor__first_in_progress_capture').group(0)
i=fn(q,'ts_query_cursor__compare_nodes');
i=i.start() if i else fn(q,'ts_query_cursor__compare_captures').start()
q=q[:i]+f+'\n'+q[i:]
wr('query.c',q)
s=rd('subtree.h');os_='\n'.join(O('subtree.h'))
s=ins(s,'static inline uint32_t ts_subtree_visible_descendant_count',re.search(r'static inline uint32_t ts_subtree_is_repetition.*?^\}\n',os_,re.S|re.M).group(0)+'\n',False)
wr('subtree.h',s)
s=rd('tree_cursor.h');m=re.search(r'static inline Subtree ts_tree_cursor_current_subtree.*?^\}\n',open(T+'tools/orig/lib/src/tree_cursor.h').read(),re.S|re.M).group(0)
k=s.rfind('\n#endif') ; s=s[:k]+'\n'+m+s[k:]
wr('tree_cursor.h',s)
