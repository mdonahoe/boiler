import re,subprocess
g=subprocess.check_output(['git','show','HEAD:src/jv.c']).decode()
def fn(h):
    i=g.index('\n'+h)+1; s=g[i:g.index('\n}\n',i)+3]
    s=re.sub(r'^ *assert\((?:[^;]*);\n','',s,flags=re.M); s=re.sub(r'^ *jv_(mem_)?free\(.*\n','',s,flags=re.M); s=re.sub(r'^ *jvp_string_free\(.*\n','',s,flags=re.M)
    return s+'\n'
t=open('src/jv.c').read()
t=t[:t.index('/*\n * Objects (internal')]
t=t.replace("  jvp_literal_number* n = malloc(\n","  int units = literal_length;\n  jvp_literal_number* n = malloc(\n").replace('* literal_length','* units')
t=t.replace('static int jvp_string_equal',fn('static uint32_t rotl32')+fn('static uint32_t jvp_string_hash')+'static int jvp_string_equal')
i=t.index('static uint32_t jvp_string_hash'); 
h=t[i:]; h=h.replace('  if (str->length_hashed & 1)\n    return str->hash;\n','').replace('jvp_string_length(str)','str->length').replace('  str->length_hashed |= 1;\n  str->hash = h1;\n','').replace('(int)str','str').replace('          JQ_FALLTHROUGH;\n','')
h=h.replace('= HASH_SEED','= 0x432A9843') if 0 else h
t=t[:i]+h
t=t.replace('static uint32_t rotl32','static const uint32_t HASH_SEED = 0x432A9843;\n\nstatic uint32_t rotl32')
o='''/*
 * Objects (internal helpers)
 */

struct object_slot {
  int next; /* next slot with same hash, for collisions */
  jv string;
  jv value;
};

typedef struct {
  int next_free;
  struct object_slot elements[];
} jvp_object;

'''+fn('static jv jvp_object_new')+fn('static jvp_object* jvp_object_ptr')
for h in ['static uint32_t jvp_object_mask','static int* jvp_object_buckets','static int* jvp_object_find_bucket','static struct object_slot* jvp_object_get_slot','static struct object_slot* jvp_object_next_slot','static struct object_slot* jvp_object_find_slot','static struct object_slot* jvp_object_add_slot','static int jvp_object_rehash','static int jvp_object_write','jv jv_object(void)','jv jv_object_set','int jv_object_length']: o+=fn(h)
o+='enum { ITER_FINISHED = -2 };\n\n'
for h in ['int jv_object_iter_valid','int jv_object_iter(','int jv_object_iter_next','jv jv_object_iter_key','jv jv_object_iter_value']: o+=fn(h)
o=re.sub(r'jvp_object_size\((\w+)\)',r'\1.size',o)
o=o.replace('jvp_object_length(object)','jvp_object_ptr(object)->next_free')
for a,b in [('jv_mem_alloc','malloc'),('  obj->refcnt.count = 1;\n',''),('    obj->elements[i].hash = 0;\n',''),('    obj->elements[i].value = JV_NULL;\n',''),('    obj->elements[i].next = i - 1;\n',''),
 ('JVP_FLAGS_OBJECT, 0, 0, size, {&obj->refcnt}','JV_OBJECT, size, obj'),('o.u.ptr','o.ptr'),('  uint32_t hash = jvp_string_hash(keystr);\n',''),('curr->hash == hash && ',''),('  newslot->hash = jvp_string_hash(key);\n',''),
 ('  if (size > INT_MAX >> 2)\n    return 0;\n',''),('    if (jv_get_kind(slot->string) == JV_KIND_NULL) continue;\n',''),('  *object = jvp_object_unshare(*object);\n',''),
 ('    slot->value = jv_invalid();\n',''),('  if (slot) {\n  } else {\n    if (!jvp_object_rehash(object)) {\n      *valpp = NULL;\n      return 0;\n    }\n','  if (!slot) {\n    jvp_object_rehash(object);\n'),
 ('  if (!jvp_object_write(&object, key, &slot)) {\n    return jv_invalid_with_msg(jv_string("Object too big"));\n  }\n','  jvp_object_write(&object, key, &slot);\n'),
 ('JV_KIND_','JV_'),('= JV_NULL','= JVNULL'),('jv_copy(s)','s')]:
    if a not in o: print('MISS',a[:50])
    o=o.replace(a,b)
o=re.sub(r'jv_copy\((.*)\);',r'\1;',o)
open('src/jv.c','w').write(t+o)
p=open('src/jv_parse.c').read()
p=p.replace('  return jv_invalid_with_msg(jv_string_vfmt(fmt, ap));','  jv e = jv_string_vfmt(fmt, ap);\n  return jv_invalid_with_msg(e);')
open('src/jv_parse.c','w').write(p)
m=open('src/main.c').read().replace('static void process','static int process'); open('src/main.c','w').write(m)
h=open('src/jv.h').read().replace('int jv_string_length_bytes','int jv_string_length_bytes').replace('jv jv_string_sized(const','jv jv_string(const char*);\njv jv_string_sized(const'); open('src/jv.h','w').write(h)
