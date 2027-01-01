exec(open('../tools/fix1.py').read().split("sub('src/main.c'")[0])
sub('src/jv.c',('static const uint32_t HASH_SEED','static uint32_t jvp_string_length(jvp_string* s) {\n  return s->length;\n}\n\nstatic const uint32_t HASH_SEED'),('int len = str->length','int len = jvp_string_length(str)'),
('if (stra->length != strb->length) return 0','if (jvp_string_length(stra) != jvp_string_length(strb)) return 0'),('strb->data, stra->length)','strb->data, jvp_string_length(stra))'),
('  return jvp_string_ptr(j)->length;','  int r = jvp_string_length(jvp_string_ptr(j));\n  return r;'),
('      return jv_string(buf);','      jv ret = jv_string_ed(buf, n);\n      return ret;'),('    vsnprintf(buf','    int n = vsnprintf(buf'),
)
