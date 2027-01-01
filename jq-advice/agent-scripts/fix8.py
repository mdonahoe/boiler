exec(open('../tools/fix1.py').read().split("sub('src/main.c'")[0])
sub('src/jv.c',('jv_array_e(','jv_array_('),('int jv_array_length(jv j) {\n  return j.size;\n}\n\njv jv_array_get(jv j, int idx) {\n  return jvp_array_ptr(j)->elements[idx];\n}\n\n',''),
('static jv* jvp_array_write','int jv_array_length(jv a) {\n  return a.size;\n}\n\njv jv_array_e(jv a, int i) {\n    jvp_array* array = jvp_array_ptr(a);\n    return array->elements[i];\n}\n\nstatic jv* jvp_array_write'))
sub('src/jv.h',('jv_array_get','jv_array_e'))
