def sub(f,*rs):
    t=open(f).read()
    for a,b in rs:
        if a not in t: print('MISSING',f,a[:50])
        t=t.replace(a,b)
    open(f,'w').write(t)
sub('src/main.c',('#include <stdio.h>\n#include <stdlib.h>','#include <stdlib.h>\n#include <stdio.h>'),('int main() {\n  int ret = 0;','int main() {\n  int r = 0;') if 0 else ('exit(ret)','exit(ret)'))
sub('src/util.c',('0xff','0'),('    char *r;\n','    char *r;\n'),('    r = fgets(buf, sizeof(buf), current_input);\n    if (r == NULL)\n      buf[0] = 0;\n','    (r = fgets(buf, sizeof(buf), current_input)\n      );\n'))
sub('src/jv_parse.c',('parse_check_done','check_done'),('parse_token','token'),('jv_number_with_literal','jv_number'),('JV_KIND_','JV_'))
sub('src/jv.h',('jv_number_with_literal','jv_number'),('JV_KIND_','JV_'))
sub('src/jv_print.c',('JV_KIND_','JV_'),('''      default:
        snprintf(buf, sizeof(buf), "\\\\u%04x", c);
      put_str(buf, F);
      }
    } else
        put_buf(cstart, i - cstart, F);
''','''      default:
        unicode_escape = 1;
      }
    } else
        put_buf(cstart, i - cstart, F);
    if (unicode_escape) {
        snprintf(buf, sizeof(buf), "\\\\u%04x", c);
      put_str(buf, F);
    }
'''),("&c))) {\n","&c))) {\n    int unicode_escape = 0;\n"))
t=open('src/jv.c').read()
i=t.index('static jv jvp_literal_number_new'); j=t.index('  decContext *ctx = tsd_dec_ctx_get();')
t=t[:i]+'''typedef struct {
  decNumber num_decimal; // must be the last field in the structure for memory management
} jvp_literal_number;

static jvp_literal_number* jvp_literal_number_alloc(unsigned literal_length) {
  jvp_literal_number* n = malloc(
    sizeof(jvp_literal_number)
    + sizeof(decNumberUnit) * literal_length
  );
  return n;
}

jv jv_number(const char * literal) {
  jvp_literal_number* n = jvp_literal_number_alloc(strlen(literal));

'''+t[j:].replace('decNumberFromString(n,','decNumberFromString(&n->num_decimal,',1).replace('decNumberIsNaN(n)','decNumberIsNaN(&n->num_decimal)').replace('n->digits > 1 || *n->lsu','n->num_decimal.digits > 1 || *n->num_decimal.lsu')
t+='''
static struct object_slot* jvp_object_find_slot(jv object, jv keystr, int bucket) {
  for (struct object_slot* curr = jvp_object_get_slot(object, bucket);
       curr;
       curr = jvp_object_next_slot(object, curr))
    if (jvp_string_equal(keystr, curr->string))
      return curr;
  return 0;
}

static jv jvp_object_rehash(jv object) {
  int size = object.size;
  jv new_object = jvp_object_new(size * 2);
  for (int i=0; i<size; i++) {
    struct object_slot* slot = jvp_object_get_slot(object, i);
    struct object_slot* new_slot = jvp_object_get_slot(new_object, i);
    *new_slot = *slot;
  }
  return new_object;
}

/*
 * Objects (public interface)
 */
'''
t=t.replace('JV_KIND_','JV_')
open('src/jv.c','w').write(t)
