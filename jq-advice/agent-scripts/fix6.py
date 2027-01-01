exec(open('../tools/fix1.py').read().split("sub('src/main.c'")[0])
p=open('src/jv_parse.c').read(); i=p.index('static pfunc value('); j=p.index('static void push')
p=p[:i]+'''static pfunc value(jv val) {
    if (jv_is_valid(next))
      return "Expected separator between values";
  next = val;
  return 0;
}

'''+p[j:]
open('src/jv_parse.c','w').write(p)
sub('src/jv.c',('decNumberToString(j.ptr, literal)','decNumberToString(dec, literal)'),('  char literal[DEC','  decNumber *dec = jvp_dec_number_ptr(j);\n  char literal[DEC'),('decNumber *pdec = n.ptr;','decNumber *pdec = jvp_dec_number_ptr(n);'),('static jvp_literal_number* jvp_literal_number_alloc','static decNumber* jvp_dec_number_ptr(jv j) {\n  return j.ptr;\n}\n\nstatic jvp_literal_number* jvp_literal_number_alloc'))
sub('src/jv_dtoa.c',('		rv = MALLOC(k);','	int x;\n		x = k;\n		rv = MALLOC(x);'))
sub('src/jv_dtoa.c',('	int *rv;\n	int x;\n','	int x;\n	int *rv;\n'))
