exec(open('../tools/fix1.py').read().split("sub('src/main.c'")[0])
sub('src/jv.c',('  jvp_string* s = malloc(sizeof(jvp_string) + maxlength);','  jvp_string* s = jvp_string_alloc(maxlength);'),('/* Copy a UTF8 string','static jvp_string* jvp_string_alloc(uint32_t size) {\n  jvp_string* s = malloc(sizeof(jvp_string) + size);\n  return s;\n}\n\n/* Copy a UTF8 string'))
sub('src/jv.c',('const char* data, uint32_t length','const char* data, int length'))
