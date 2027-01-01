import re,subprocess,os
O='../tools/.original/src/'
def load(f):
    s=open(O+f,encoding='latin-1').read(); open('src/'+f,'w',encoding='latin-1').write(s)
    # headers needed for pp
    return s
def pp(f):
    subprocess.run(['python3','../tools/pp.py','src/'+f,'-I../tools/.original/src','-I../tools/.original/vendor','-I../tools/.original/vendor/decNumber','-I../tools/.original'])
    return open('src/'+f,encoding='latin-1').read()
def strip(s):
    s=re.sub(r'^ *assert\((?:[^;])*\);\n','',s,flags=re.M)
    s=re.sub(r'^ *(?:jv_free|jv_mem_free|parser_reset|jvp_array_free|jvp_string_free|jvp_object_free|jvp_dtoa_context_free|jvp_dtoa_context_init)\([^;]*\);\n','',s,flags=re.M)
    for _ in range(3): s=re.sub(r'\bjv_copy(\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\))',r'\1',s)
    return s.replace('jv_mem_alloc(','malloc(').replace('jv_mem_realloc(','realloc(').replace('jv_mem_calloc(','calloc(')
def funcs(s,keep):
    L=s.split('\n'); out=[]; i=0
    while i<len(L):
        l=L[i]
        m=re.match(r'(?:static |const |struct |unsigned |enum )*[\w]+\*? .*?\*?(\w+)\(.*',l)
        if m and not l.startswith(('#','typedef','}',' ')) and '=' not in l.split('(')[0]:
            j=i
            while not (L[j].startswith('}') or (j-i<4 and L[j].rstrip().endswith(';') and '{' not in ''.join(L[i:j+1]))or (L[j].endswith('}') and j==i)): j+=1
            if m[1] in keep: out+=L[i:j+1]
            i=j+1
        else: out.append(l); i+=1
    return '\n'.join(out)
W=lambda f,s: open('src/'+f,'w',encoding='latin-1').write('\n'.join(l for l in s.split('\n') if l.strip())+'\n')
for f in os.listdir('src'):
    if f.endswith('.o'): os.remove('src/'+f)
# jv.c
load('jv.c'); s=strip(pp('jv.c'))
s=funcs(s,'''jv_get_kind jv_true jv_false jv_null jv_invalid_with_msg jv_invalid jv_invalid_get_msg jv_invalid_has_msg jvp_literal_number_ptr jvp_dec_number_ptr
 jvp_literal_number_alloc jvp_literal_number_new jvp_literal_number_literal jv_number_get_literal jv_number_with_literal jv_number jv_number_value imax jvp_array_ptr jvp_array_alloc jvp_array_new jvp_array_length jvp_array_read jvp_array_write
 jv_array jv_array_sized jv_array_length jv_array_get jv_array_set jv_array_append jvp_string_ptr jvp_string_alloc jvp_string_copy_replace_bad jvp_string_length jvp_string_equal jv_string_sized jv_string jv_string_length_bytes jv_string_value jv_string_vfmt
 jvp_object_new jvp_object_ptr jvp_object_size jvp_object_get_slot jvp_object_find_slot jvp_object_add_slot jvp_object_rehash jvp_object_write jvp_object_length jv_object jv_object_set jv_object_length jv_object_iter_valid jv_object_iter jv_object_iter_next jv_object_iter_key jv_object_iter_value'''.split())
W('jv.c',s)
# print
load('jv_print.c'); s=strip(pp('jv_print.c'))
s=funcs(s,'put_buf put_char put_str put_indent jvp_dump_string jv_dump_term jv_dumpf jv_dump'.split())
s=s.replace(', F, S, flags & JV_PRINT_ISATTY)',', F)').replace(', F, S, T)',', F)').replace(', F, S)',', F)').replace('fout, strout, T','fout').replace(', FILE* fout, jv* strout, int T)',', FILE* fout)').replace('int ascii_only, FILE* F, jv* S, int T','FILE* F').replace('FILE *fout, jv *strout, int is_tty','FILE *fout')
s=re.sub(r'^.*if \(color\).*;\n','',s,flags=re.M)
s=s.replace('flags & JV_PRINT_ASCII, F','F').replace('int n, int flags','int n').replace(' + 1, flags, F',' + 1, F').replace('(indent, flags, F','(indent, F').replace('C, ','').replace('struct dtoa_context* ','').replace('jv x, int flags','jv x').replace(' flags, ',' ')
W('jv_print.c',s)
load('jv_parse.c'); s=strip(pp('jv_parse.c'))
s=funcs(s,'value push parse_token tokenadd unhex4 found_string check_literal classify parse_check_done scan jv_parser_new jv_parser_remaining jv_parser_set_buf make_error jv_parser_next'.split())
W('jv_parse.c',s)
load('jv.h'); W('jv.h',pp('jv.h'))
