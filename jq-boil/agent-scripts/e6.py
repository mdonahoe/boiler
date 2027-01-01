exec(open('../tools/e3.py').read().split("F('src/jv_parse.c'")[0])
F('src/jv.c',('j < a->size','j < jv_length(*a)'),
('static jv* jvp_array_write(','''static jv* jvp_array_read(jv a, int i) {
    jvp_array* array = jvp_array_ptr(a);
    return &array->elements[i];
}

static jv* jvp_array_write('''),
('  return jvp_array_ptr(j)->elements[idx];\n','  jv* slot = jvp_array_read(j, idx);\n  jv val;\n    val = *slot;\n  return val;\n'),
('jvp_object_buckets','jvp_object_bucket'),
('''  if (!slot)
  slot = jvp_object_add_slot(*object, key, bucket);
  if (!slot) {
    jvp_object_rehash(object);
''','''  if (slot) {
    // already has the key
    *valpp = &slot->value;
    return 1;
  }
  slot = jvp_object_add_slot(*object, key, bucket);
  if (slot) {
  } else {
    jvp_object_rehash(object)
      ;
'''),
('  return jvp_object_get_slot(object, iter)->string;','  jv s = jvp_object_get_slot(object, iter)->string;\n  return s;'))
