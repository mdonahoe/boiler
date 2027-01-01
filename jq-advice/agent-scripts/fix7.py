exec(open('../tools/fix1.py').read().split("sub('src/main.c'")[0])
sub('src/jv.c',('static jv* jvp_array_write','static jv jv_array_e(unsigned size) {\n  jv r = {JV_ARRAY, 0, jvp_array_alloc(size)};\n  return r;\n}\n\nstatic jv* jvp_array_write'),
('  jv r = {JV_ARRAY, 0, jvp_array_alloc(16)};\n  return r;','  return jv_array_e(16);'),
('jv jv_array_append(jv j, jv val) {\n  jv* slot = jvp_array_write(&j, j.size);\n  *slot = val;\n  return j;\n}','jv jv_array_set(jv j, int idx, jv val) {\n  jv* slot = jvp_array_write(&j, idx);\n  *slot = val;\n  return j;\n}\n\njv jv_array_append(jv j, jv val) {\n  return jv_array_set(j, jv_array_length(j), val);\n}'))
