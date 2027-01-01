exec(open('../tools/e3.py').read().split("F('src/jv_parse.c'")[0])
F('src/util.c',('    res = fgets(buf, sizeof(buf), current_input);','    (res = fgets(buf, sizeof(buf), current_input))\n      ;'))
F('src/jv.c',('  decContext *ctx = malloc(sizeof(decContext));','  decContext *ctx;\n  ctx = malloc(sizeof(decContext));'),
('''  jvp_object* obj = malloc(''','''  jvp_object* obj = malloc('''),
('''  obj->next_free = 0;''','''  for (int i=0; i<size; i++)
    obj->elements[i].string = JV_NULL;
  obj->next_free = 0;'''),
('''static int jvp_object_write(''','''static int jvp_object_write('''),
('''    iter++;
    if (iter >= jvp_object_ptr(object)->next_free)
      return ITER_FINISHED;
''','''  struct object_slot* slot;
    iter++;
    if (iter >= jvp_object_size(object))
      return ITER_FINISHED;
    slot = jvp_object_get_slot(object, iter);
  if (jv_get_kind(slot->string) == JV_KIND_NULL)
      return ITER_FINISHED;
'''),
('''/*
 * Objects (public interface)
 */
''','''int jv_object_length(jv object) {
  int n = 0;
  for (int i=0; i<jvp_object_size(object); i++) {
    struct object_slot* slot = jvp_object_get_slot(object, i);
    if (jv_get_kind(slot->string) != JV_KIND_NULL) n++;
  }
  return n;
}

/*
 * Objects (public interface)
 */
'''))
F('src/jv.c',('''    slot = jvp_object_get_slot(object, iter);
  if (jv_get_kind(slot->string) == JV_KIND_NULL)
      return ITER_FINISHED;
''',''),('''  struct object_slot* slot;
    iter++;''','''  struct object_slot* slot;
  do {
    iter++;'''),('''      return ITER_FINISHED;
  return iter;''','''      return ITER_FINISHED;
    slot = jvp_object_get_slot(object, iter);
  } while (jv_get_kind(slot->string) == JV_KIND_NULL);
  return iter;'''))
F('src/jv_print.c',('''if (jv_length(x) == 0) {
      put_str("{}"''','''if (jv_object_length(x) == 0) {
      put_str("{}"'''))
F('src/jv_parse.c',('''        return "Unmatched '}'";
      if (jv_length(''','''        return "Unmatched '}'";
      if (jv_object_length('''))
F('src/jv.h',('int jv_object_iter_next','int jv_object_length(jv object);\nint jv_object_iter_next'))
import re
for p in('src/jv_dtoa.c','src/jv_dtoa_tsd.c'):
    F(p,('jv_mem_alloc','malloc'),('jv_mem_free','free'),('#include "jv_alloc.h"\n',''))
p='src/jv_dtoa_tsd.c';s=open(p).read()
i=s.index('static pthread_once');
s='''#include <stdlib.h>
#include "jv_dtoa_tsd.h"
#include "jv_dtoa.h"
struct dtoa_context *tsd_dtoa_context_get(void) {
  struct dtoa_context *ctx;
    ctx = malloc(sizeof(struct dtoa_context));
    jvp_dtoa_context_init(ctx);
  return ctx;
}
'''
open(p,'w').write(s)
