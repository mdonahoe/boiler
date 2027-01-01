exec(open('../tools/e3.py').read().split("F('src/jv_parse.c'")[0])
F('src/util.c',('  FILE* current_input;\n','  FILE* current_input;\n  int files;\n'),
('''  if (current_input && feof(current_input))
      current_input = NULL;
      else
        current_input = stdin;
''','''        current_input = stdin;
'''),
('''  if (current_input) {
    memset''','''    char *res;
    memset'''),
('    if (fgets(buf, sizeof(buf), current_input)) {','    res = fgets(buf, sizeof(buf), current_input);\n    if (res == NULL)\n        files++;\n    else {'),
('''+ 1;
    }
  }
''','''+ 1;
    }
'''),('return !current_input','return files'))
F('Makefile',('SOURCES','S'))
F('src/jv.c',('#define JVP_KIND(j)   ((j).kind_flags & KIND_MASK)','#define JVP_FLAGS(j)  ((j).kind_flags)\n#define JVP_KIND(j)   (JVP_FLAGS(j) & KIND_MASK)'),
('((j).kind_flags == flags)','(JVP_FLAGS(j) == flags)'),
('typedef struct {\n  char data[];','typedef struct {\n  uint32_t hash;\n  char data[];'),
('''  s->data[length] = 0;
  jv r''','''  s->data[length] = 0;
  jv r'''),
('''  int next_free;
  struct''','''  int next_free;
  struct'''),
('''int jv_object_length(jv object) {
  return jvp_object_ptr(object)->next_free;
}
''','''enum { ITER_FINISHED = -2 };

int jv_object_iter_valid(jv object, int i) {
  return i != ITER_FINISHED;
}

int jv_object_iter_next(jv object, int iter) {
    iter++;
    if (iter >= jvp_object_ptr(object)->next_free)
      return ITER_FINISHED;
  return iter;
}
'''))
F('src/jv_parse.c',('parse_check_done','check_done'),('parse_token','token'))
F('src/jv_print.c',('''          i++;
        }
        if (i >= jv_length(x)) {
          break;
        }
''','''          i = jv_object_iter_next(x, i);
        }
        if (!jv_object_iter_valid(x, i)) break;
'''))
s=open('src/jv.h').read()
g='jv jv_array_get(jv, int);\njv jv_array_append(jv, jv);\n'
s=s.replace(g,'').replace('#define jv_array_foreach',g+'#define jv_array_foreach').replace('jv jv_object_iter_key(jv, int);','int jv_object_iter_next(jv, int);\nint jv_object_iter_valid(jv, int);\njv jv_object_iter_key(jv, int);')
open('src/jv.h','w').write(s)
