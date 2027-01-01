import re
p='src/jv_print.c'; s=open(p).read()
def R(a,b,c=1):
    global s
    if a not in s: print("MISSING",repr(a)[:70]); return
    s=s.replace(a,b) if c==0 else s.replace(a,b,c)
def C(a,b,keep=True):
    global s
    try: i=s.index(a); j=s.index(b,i)
    except ValueError: print("MISSING",a[:50],'|',b[:50]); return
    s=s[:i]+s[j+(0 if keep else len(b)):]
R('#include "jv_private.h"\n','#include "jv_private.h"\n')
C('#define ESC','static void put_buf(')
R('''  if (strout) {
    *strout = jv_string_append_buf(*strout, s, len);
  } else {
  fwrite(s, 1, len, fout);
  }
''','  fwrite(s, 1, len, fout);\n')
R('FILE *fout, jv *strout, int is_tty','FILE *fout')
C('static void put_char(','static void put_str(')
R('FILE* fout, jv* strout, int T','FILE* fout',0)
R('fout, strout, T)','fout)',0)
R('int n, int flags, FILE* fout','int n')
R('''  if (flags & JV_PRINT_TAB) {
    while (n--)
      put_char('\\t', fout);
  } else {
    n *= ((flags & (JV_PRINT_SPACE0 | JV_PRINT_SPACE1 | JV_PRINT_SPACE2)) >> 8);
    while (n--)
      put_char(' ', fout);
  }
''','''    n *= 2;
    while (n--)
      putchar(' ');
''')
s=re.sub(r"put_char\((.*?), F, S, (T|flags & JV_PRINT_ISATTY)\);",r"putchar(\1);",s)
R('int ascii_only, FILE* F, jv* S, int T','FILE* F')
R(', F, S, T)',', F)',0)
R(', F, S, flags & JV_PRINT_ISATTY)',', F)',0)
R('  assert(jv_get_kind(str) == JV_KIND_STRING);\n','')
R('    assert(c != -1);\n',''); R('  assert(c != -1);\n','')
R('  char buf[32];\n','')
R('''      if (ascii_only) {
        unicode_escape = 1;
      } else {
        put_buf(cstart, i - cstart, F);
      }
''','        put_buf(cstart, i - cstart, F);\n')
R('''    int unicode_escape = 0;
''','')
C('''        unicode_escape = 1;
        break;
      }
''','    } else {\n')
R('      default:\n    } else {\n','''      default:
        printf("\\\\u%04x", c);
      }
    } else {
''')
# snprintf line lies after the else branch; handle order below
C('    if (unicode_escape) {','''  putchar('"');
}''')
s=s.replace("""        put_buf(cstart, i - cstart, F);
    }
  putchar('"');""","""        put_buf(cstart, i - cstart, F);
    }
  }
  putchar('"');""")
C('static void put_refcnt','static void jv_dump_term')
s=re.sub(r'\n *if \(color\) put_str.*','',s)
s=re.sub(r'\n *if \(flags & JV_PRINT_REFCOUNT\)\n.*','',s)
C('  const char* color = 0;','  if (indent > MAX')
C('  default:\n  case JV_KIND_INVALID','  case JV_KIND_NULL:')
s=re.sub(r"( *)if \(flags & JV_PRINT_PRETTY\) \{\n((?:.*\n){1,2}?)\s*\}\n",r"\2",s)
s=re.sub(r'put_indent\((.*?), flags, F\)',r'put_indent(\1)',s)
R('jv x, int flags, int indent, FILE* F, jv* S','jv x, int indent, FILE* F')
s=re.sub(r'jv_dump_term\(C, (\w+), flags, indent \+ 1, F, S\)',r'jv_dump_term(C, \1, indent + 1, F)',s)
R('jv_dump_term(C, jv_null(), flags, indent, F, S)','jv_dump_term(C, jv_null(), indent, F)')
C('        if (d != d) {','          // Normalise')
C('''          put_str(jvp_dtoa_fmt(C, buf, d), F);
        }
''','      }\n')
R('''-DBL_MAX;
      }
''','''-DBL_MAX;
          put_str(jvp_dtoa_fmt(C, buf, d), F);
      }
''')
R(', flags & JV_PRINT_ASCII, F)',', F)',0)
C('    jv keyset','    while (1) {')
C('      if (flags & JV_PRINT_SORTED) {','        if (first) {\n          i = jv_object_iter(x);')
R('''value(x, i);
      }
''','value(x, i);\n')
i=s.index('  jv_free(x);\n  if (color)'); j=s.index('void jv_dumpf')
s=s[:i]+'  jv_free(x);\n}\n\n'+s[j:]
R('FILE *f, int flags','FILE *f'); R('x, flags, 0, f, 0)','x, 0, f)')
i=s.index('void jv_dump('); s=s[:i]
open(p,'w').write(s)

p='src/jv_parse.c'; s=open(p).read()
ST='JV_PARSE_STREAMING'
C('enum last_seen {','struct jv_parser {')
R('  int flags;\n',''); R('  jv path; ','  //jv path; ') if 0 else None
s=re.sub(r'\n  (jv path|enum last_seen last_seen|jv output);.*','',s)
R('    JV_PARSER_STRING_ESCAPE,\n    JV_PARSER_WAITING_FOR_RS // parse error, waiting for RS\n','    JV_PARSER_STRING_ESCAPE,\n')
R('  unsigned int last_ch_was_ws:1;\n','')
C('  p->flags = flags;\n','  p->stack = 0;')
R('parser_init(struct jv_parser* p, int flags)','parser_init(struct jv_parser* p)')
s=s.replace('  p->last_seen = JV_LAST_NONE;\n  p->output = jv_invalid();\n','',1)
R('''  if ((p->flags & JV_PARSE_SEQ))
    p->st = JV_PARSER_WAITING_FOR_RS;
  else
''','')
R('  p->last_ch_was_ws = 0;\n','')
C('static void parser_reset','static pfunc value(')
C('  if ((p->flags & JV_PARSE_STREAMING)) {','    if (jv_is_valid(p->next)) {\n      jv_free(val)')
R('''between values";
    }
  }
''','''between values";
    }
''')
s=re.sub(r'\n *assert\(.*?\);(?=\n)','',s)
C('static pfunc stream_token','static void tokenadd')
C('static int stream_check_done','#define check_done(p, o)')
C('#define check_done(p, o)','static pfunc scan(')
s=s.replace('check_done(p, out)','parse_check_done(p, out)').replace('TRY(token(p, ch))','TRY(parse_token(p, ch))')
C('  if ((p->flags & JV_PARSE_SEQ)\n','  presult answer = 0;')
R('  p->last_ch_was_ws = 0;\n','')
R('    if (cls == WHITESPACE)\n      p->last_ch_was_ws = 1;\n','')
R('    case INVALID:\n      return "Invalid character";\n',''); R('  QUOTE,\n  INVALID\n','  QUOTE,\n')
R('jv_parser_new(int flags)','jv_parser_new()'); R('parser_init(p, flags);\n  p->flags = flags;','parser_init(p);')
C('void jv_parser_free','static const unsigned char UTF8')
C('  assert((p->curr_buf == 0','  while (length > 0')
R('  if ((p->flags & JV_PARSE_STREAM_ERRORS))\n    return JV_ARRAY(e, jv_copy(p->path));\n','')
R('''  if (p->bom_strip_position == 0xff) {
    if (!(p->flags & JV_PARSE_SEQ))
      return jv_invalid_with_msg(jv_string("Malformed BOM"));
    p->st =JV_PARSER_WAITING_FOR_RS;
    parser_reset(p);
  }
''','''  if (p->bom_strip_position == 0xff)
      return jv_invalid_with_msg(jv_string("Malformed BOM"));
''')
R('  if ((p->flags & JV_PARSE_STREAMING) && stream_check_done(p, &value))\n    return value;\n','')
C('    if (p->st == JV_PARSER_WAITING_FOR_RS) {','    msg = scan(')
C("    if (ch != '\\036'",'    value = make_error(p, "%s at line %d, column %d", msg')
C('    parser_reset(p);\n    if (!(p','    return value;\n  } else if')
C('    if (p->st == JV_PARSER_WAITING_FOR_RS)','    if (p->st != JV_PARSER_NORMAL)')
s=s.replace('      parser_reset(p);\n      p->st = JV_PARSER_WAITING_FOR_RS;\n','')
R('''    if (((p->flags & JV_PARSE_STREAMING) && p->stacklen != 0) ||
        (!(p->flags & JV_PARSE_STREAMING) && p->stackpos != 0)) {''','''    if (
        (p->stackpos != 0)) {''')
R('''    if ((p->flags & JV_PARSE_STREAMING) && jv_is_valid(p->next)) {
      value = JV_ARRAY(jv_copy(p->path), p->next); // except in streaming mode we've got to make it [path,value]
    } else {
      value = p->next;
    }
''','      value = p->next;\n')
C('    if ((p->flags & JV_PARSE_SEQ) && !p->last','    return value;\n  }\n}')
i=s.index('jv jv_parse_sized_custom'); s=s[:i]
open(p,'w').write(s)
p='src/main.c'; s=open(p).read(); s=s.replace('jv_dump(u)','jv_dumpf(u, stdout)'); open(p,'w').write(s)
p='src/jv.h'; s=open(p).read(); print(s[s.index('jv_print') if 'jv_print' in s else 0:][:1] , re.findall(r'.*(?:jv_dump|jv_parser|jv_show|jv_parse).*',s))
s=re.sub(r'\n(?:void|jv|char \*|char\*) ?(?:jv_dump\w*|jv_show|jv_parse|jv_parse_\w+|jv_parser_free)\(.*(?=\n)',lambda m: '\nvoid jv_dumpf(jv, FILE *f);' if 'dumpf' in m[0] else '',s)
s=s.replace('jv_parser_new(int)','jv_parser_new()')
open(p,'w').write(s)
