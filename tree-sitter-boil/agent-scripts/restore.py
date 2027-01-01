import difflib,re,sys
T='/tmp/claude-0/s/458575124780/scratchpad/k/tree-sitter-boil/'
F={'query.c':'ts_query__parse_string_literal ts_query__parse_predicate ts_query__parse_pattern ts_query__add_negated_fields ts_query_new ts_query_cursor__compare_captures ts_query_cursor__compare_nodes ts_query_cursor__should_descend ts_query_cursor__advance ts_query__perform_analysis ts_query__analyze_patterns analysis_state__has_supertype ts_query_cursor__copy_state stream_advance stream_scan_identifier quantifier_x',
'parser.c':'ts_parser__do_all_potential_reductions ts_parser__condense_stack ts_parser__lex ts_parser__select_tree ts_parser__reduce ts_parser__advance ts_parser__recover ts_parser__handle_error',
'subtree.c':'ts_external_scanner_state_init ts_subtree_set_symbol ts_subtree_last_external_token ts_subtree_compare',
'lexer.c':'ts_lexer__get_column','stack.c':'','node.c':'ts_node_child_by_field_id ts_node__child ts_node_child_iterator_next','tree_cursor.c':'ts_tree_cursor_current_status ts_tree_cursor_child_iterator_next ts_tree_cursor_goto_sibling_internal','language.c':'ts_language_symbol_for_name ts_language_table_entry ts_language_subtypes ts_language_is_reserved_word ts_language_symbol_metadata ts_language_public_symbol'}
BAD=re.compile(r'LOG|DEBUG|capture_quantifiers_|quantifier|ts_assert|_delete|_release|ts_free|wasm|_retain|logger|has_scanner_error|reusable_node|breakdown|abi_version|error_offset = step|progress|options|dot_graph|did_exceed|included_range|operation_count')
for f,fs in F.items():
    fs=set(fs.split())
    o=open(T+'tools/orig/lib/src/'+f).read().split('\n'); p=T+'workspace/lib/src/'+f; c=open(p).read().split('\n')
    fn=[];cur=''
    for l in o:
        m=re.match(r'^(?!#|typedef|//)[\w].*?(\w+)\(',l)
        if m: cur=m.group(1)
        fn.append(cur)
        if l=='}':cur=''
    out=[];n=0
    for tag,a,b,x,y in difflib.SequenceMatcher(None,o,c,False).get_opcodes():
        if tag!='delete': out+=c[x:y]
        elif fn[a] in fs or fn[b-1] in fs:
            h=[i for i in range(a,b)]
            code=[o[i] for i in h if fn[i] in fs]
            if not any(BAD.search(l) for l in code) and ''.join(code).strip() and ''.join(code).count('{')==''.join(code).count('}'):
                out+=code;n+=1; print(f,a,len(code),code[0][:70] or code[1][:70] if len(code)>1 else code[0])
            elif [l for l in code if l.strip() and not l.strip().startswith('//')]: print('   SKIP',f,a+1,b,fn[a])
    open(p,'w').write('\n'.join(out))
