import re,subprocess
g=lambda f:subprocess.check_output(['git','show','HEAD:'+f]).decode()
# util fix
u=open('src/util.c').read()
u=u.replace("  char buf[4096];","  FILE* current_input;\n  char buf[4096];",1).replace("    char *r;\n","        current_input = stdin;\n    char *r;\n").replace("sizeof(buf), stdin)","sizeof(buf), current_input)")
u=u.replace('#include <string.h>\n#include "jq.h"','#include <string.h>\n#include "jq.h"')
open('src/util.c','w').write(u)
p=open('src/jv_print.c').read()
p=p[:p.index('static void put_indent')]+p[p.index('static void put_indent'):].replace("      putchar('\\n');\n    n *= 2","    n *= 2",1)
for ch in 'btrnf': p=p.replace('put_str("\\\\%s", F);'%ch,"putchar('\\\\');\n        putchar('%s');"%ch)
p=p.replace('i + str.size','i + jv_string_length_bytes(str)')
p+=r'''
static void jv_dump_term(jv x, int indent, FILE* F) {
  char buf[JVP_DTOA_FMT_MAX_LEN];
  if (indent > MAX_PRINT_DEPTH) {
    put_str("<skipped: too deep>", F);
  } else switch (jv_get_kind(x)) {
  case JV_KIND_NULL:
    put_str("null", F);
    break;
  case JV_KIND_FALSE:
    put_str("false", F);
    break;
  case JV_KIND_TRUE:
    put_str("true", F);
    break;
  case JV_KIND_NUMBER: {
      const char * literal_data = jv_number_get_literal(x);
      if (literal_data) {
        put_str(literal_data, F);
      } else {
        double d = jv_number_value(x);
          // Normalise infinities to something we can print in valid JSON
          if (d > DBL_MAX) d = DBL_MAX;
          if (d < -DBL_MAX) d = -DBL_MAX;
          put_str(jvp_dtoa_fmt(buf, d), F);
      }
    break;
  }
  case JV_KIND_STRING:
    jvp_dump_string(x, F);
    break;
  case JV_KIND_ARRAY: {
    if (jv_array_length(x) == 0) {
      put_str("[]", F);
      break;
    }
    putchar('[');
    jv_array_foreach(x, i, elem) {
      if (i!=0)
        putchar(',');
        putchar('\n');
        put_indent(indent + 1);
      jv_dump_term(elem, indent + 1, F);
    }
      putchar('\n');
      put_indent(indent);
    putchar(']');
    break;
  }
  case JV_KIND_OBJECT: {
    if (jv_object_length(x) == 0) {
      put_str("{}", F);
      break;
    }
    putchar('{');
    int first = 1;
    int i = 0;
    while (1) {
      jv key, value;
        if (first)
          i = jv_object_iter(x);
        else
          i = jv_object_iter_next(x, i);
        if (!jv_object_iter_valid(x, i)) break;
        key = jv_object_iter_key(x, i);
        value = jv_object_iter_value(x, i);
      if (!first)
        putchar(',');
        putchar('\n');
        put_indent(indent + 1);
      first = 0;
      jvp_dump_string(key, F);
      putchar(':');
        putchar(' ');
      jv_dump_term(value, indent + 1, F);
    }
      putchar('\n');
      put_indent(indent);
    putchar('}');
  }
  }
}

void jv_dumpf(jv x, FILE *f) {
  jv_dump_term(x, 0, f);
}
'''
open('src/jv_print.c','w').write(p)
h=open('src/jv.h').read().replace("const char* jv_string_value","int jv_string_length_bytes(jv);\nconst char* jv_string_value").replace("const char*, va_list)","const char*, va_list)")
open('src/jv.h','w').write(h)

# parser
t=g('src/jv_parse.c')
def cut(a,b): 
    i=t.index(a); return t[i:t.index(b,i)]
body=cut('static pfunc value(','static pfunc stream_token')+cut('static void tokenadd','typedef enum {\n  LITERAL')+cut('typedef enum {\n  LITERAL','static int stream_check_done')
o='''#include <stdlib.h>
#include <string.h>
#include "jv.h"
#include "jv_unicode.h"

typedef const char* presult;

#define MAX_PARSING_DEPTH (10000)

#define TRY(x) do {presult msg__ = (x); if (msg__) return msg__; } while(0)
#define pfunc presult

  const char* curr_buf;
  int curr_buf_length;
  int curr_buf_pos;
  int curr_buf_is_partial;
  unsigned bom_strip_position;

  jv* stack;                   // parser
  int stackpos;                // parser
  int stacklen;                // both (optimization; it's really pathlen for streaming)
  jv next;                     // both

  char* tokenbuf;
  int tokenpos;
  int tokenlen;

  int line, column;

  enum {
    JV_PARSER_NORMAL,
    JV_PARSER_STRING,
    JV_PARSER_STRING_ESCAPE,
  } st;

void p_init() {
  line = 1;
}

'''+body+r'''static pfunc scan(char ch, jv* out) {
  column++;
  if (ch == '\n') {
    line++;
    column = 0;
  }
  presult answer = 0;
  if (st == JV_PARSER_NORMAL) {
    chclass cls = classify(ch);
    if (cls != LITERAL) {
      TRY(check_literal());
      if (check_done(out)) answer = OK;
    }
    switch (cls) {
    case LITERAL:
      tokenadd(ch);
      break;
    case QUOTE:
      st = JV_PARSER_STRING;
      break;
    case STRUCTURE:
      TRY(token(ch));
    }
    if (check_done(out)) answer = OK;
  } else {
    if (ch == '"' && st == JV_PARSER_STRING) {
      TRY(found_string());
      st = JV_PARSER_NORMAL;
      if (check_done(out)) answer = OK;
    } else {
      tokenadd(ch);
      if (ch == '\\' && st == JV_PARSER_STRING)
        st = JV_PARSER_STRING_ESCAPE;
      else
        st = JV_PARSER_STRING;
    }
  }
  return answer;
}

static const unsigned char UTF8_BOM[] = {0xEF,0xBB,0xBF};

int jv_parser_remaining() {
  return (curr_buf_length - curr_buf_pos);
}

void jv_parser_set_buf(const char* buf, int length, int is_partial) {
  while (length > 0 && bom_strip_position < sizeof(UTF8_BOM)) {
    if ((unsigned char)*buf == UTF8_BOM[bom_strip_position]) {
      // matched a BOM character
      buf++;
      length--;
      bom_strip_position++;
    } else {
      if (bom_strip_position == 0)
        // no BOM in this document
        bom_strip_position = sizeof(UTF8_BOM);
      else
        // malformed BOM (prefix present, rest missing)
        bom_strip_position = 0xff;
    }
  }
  curr_buf = buf;
  curr_buf_length = length;
  curr_buf_pos = 0;
  curr_buf_is_partial = is_partial;
}

static jv make_error(const char *fmt, ...) {
  va_list ap;
  va_start(ap, fmt);
  return jv_invalid_with_msg(jv_string_vfmt(fmt, ap));
}

jv jv_parser_next() {
  if (bom_strip_position == 0xff)
      return jv_invalid_with_msg(jv_string("Malformed BOM"));
  jv value = jv_invalid();
  char ch;
  presult msg = 0;
  while (!msg && curr_buf_pos < curr_buf_length) {
    ch = curr_buf[curr_buf_pos++];
    msg = scan(ch, &value);
  }
  if (msg == OK) {
    return value;
  } else if (msg) {
    return make_error("%s at line %d, column %d", msg, line, column);
  } else if (curr_buf_is_partial) {
    // need another buffer
    return jv_invalid();
  } else {
    // at EOF
    if (st != JV_PARSER_NORMAL)
      return make_error("Unfinished string at EOF at line %d, column %d", line, column);
    if ((msg = check_literal()))
      return make_error("%s at EOF at line %d, column %d", msg, line, column);
    if (stackpos != 0)
      return make_error("Unfinished JSON term at EOF at line %d, column %d", line, column);
    // p->next is either invalid (nothing here, but no syntax error)
    // or valid (this is the value). either way it's the thing to return
      value = next;
    next = jv_invalid();
    return value;
  }
}
'''
o=o.replace('p->','').replace('struct jv_parser* p, ','').replace('struct jv_parser* p)',')')
o=re.sub(r'\(p, ','(',o); o=re.sub(r'\(p\)','()',o)
o=re.sub(r'jv_copy\((stack\[stackpos-1\])\)',r'\1',o)
o=o.replace('jv_mem_realloc','realloc').replace('(token(ch))','(parse_token(ch))').replace('check_done(out)','parse_check_done(out)')
o=re.sub(r'#ifdef USE_DECNUM\n(.*?)#else.*?#endif\n',r'\1',o,flags=re.S)
o=re.sub(r'^ *assert\(.*\n','',o,flags=re.M); o=re.sub(r'^ *jv_free\(.*\n','',o,flags=re.M)
o=o.replace('  WHITESPACE,\n','').replace('  QUOTE,\n  INVALID','  WHITESPACE,\n  QUOTE') if 0 else o.replace('  QUOTE,\n  INVALID\n','  QUOTE,\n')
open('src/jv_parse.c','w').write(o)
