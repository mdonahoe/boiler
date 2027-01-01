import re
def F(p,*rs):
    s=open(p).read()
    for a,b in rs:
        if a not in s: print('MISSING',p,repr(a)[:80]); continue
        s=s.replace(a,b)
    open(p,'w').write(s)
F('src/jv_parse.c',(' JV_PRINTF_LIKE(2, 3)',''),('jv_object_length(','jv_length('),('jv_array_length(','jv_length('))
F('src/jv_print.c',('jv_object_length(','jv_length('),('jv_array_length(','jv_length('),('jv_string_length_bytes(','jv_length('),
('''          i = jv_object_iter(x);
        } else {
          i = jv_object_iter_next(x, i);
        }
        if (!jv_object_iter_valid(x, i)) break;
''','''          i = 0;
        } else {
          i++;
        }
        if (i >= jv_length(x)) {
          break;
        }
'''))
F('src/jv.h',('#include <stdio.h>\n','#include <stdio.h>\n\n# define JQ_FALLTHROUGH __attribute__((fallthrough))\n'),
('int jv_array_length(jv);\n','''int jv_length(jv);
#define jv_array_foreach(a, i, x) \\
  for (int jv_len__ = jv_length(a), i=0, jv_j__ = 1;     \\
       jv_j__; jv_j__ = 0)                                              \\
    for (jv x;                                                          \\
         i < jv_len__ ?                                                 \\
           (x = jv_array_get(a, i), 1) : 0;                    \\
         i++)
'''),('int jv_string_length_bytes(jv);\n',''),('int jv_object_length(jv object);\n',''))
F('src/jv.c',
('''static int jvp_array_length(jv a) {
  return a.size;
}

''',''),('j < jvp_array_length(*a)','j < a->size') ,('''int jv_array_length(jv j) {
  int len = jvp_array_length(j);
  return len;
}

''',''),
('jv_array_length(j)','jv_length(j)'),
('''int jv_string_length_bytes(jv j) {
  int r = jvp_string_length(jvp_string_ptr(j));
  return r;
}

''',''),
('''  uint32_t length_hashed;
  char data[];''','''  char data[];'''),
('''  s->length_hashed = length;
  jv r = {JVP_FLAGS_STRING, 0, s};''','''  jv r = {JVP_FLAGS_STRING, length, s};'''),
('''static uint32_t jvp_string_length(jvp_string* s) {
  return s->length_hashed;
}

''',''),
('''  if (jvp_string_length(stra) != jvp_string_length(strb)) return 0;
  return memcmp(stra->data, strb->data, jvp_string_length(stra)) == 0;''','''  if (jv_length(a) != jv_length(b)) return 0;
  return memcmp(stra->data, strb->data, jv_length(a)) == 0;'''),
)
