exec(open('../tools/fix1.py').read().split("sub('src/main.c'")[0])
sub('src/jv.c',('== JVNULL','== JV_NULL'),('char literal[32]','char literal[DEC_NUMBER_DOUBLE_PRECISION + 1]'),('#define DEC_CONTEXT()','// the decimal precision of binary double\n#define DEC_NUMBER_DOUBLE_PRECISION   (17)\n\n#define DEC_CONTEXT()'))
p=open('src/jv_parse.c').read(); i=p.index('    if (st != JV_PARSER_NORMAL)\n      value')
open('src/jv_parse.c','w').write(p[:i]+'''    if (st != JV_PARSER_NORMAL) {
      value = make_error("Unfinished string at EOF at line %d, column %d", line, column);
      return value;
    }
    if ((msg = check_literal())) {
      value = make_error("%s at EOF at line %d, column %d", msg, line, column);
      return value;
    }
    if (stackpos != 0) {
      value = make_error("Unfinished JSON term at EOF at line %d, column %d", line, column);
      return value;
    }
    // p->next is either invalid (nothing here, but no syntax error)
    // or valid (this is the value). either way it's the thing to return
      value = next;
    next = jv_invalid();
  }
    return value;
}
''')
sub('src/jv_dtoa.c',('		1e0, 1e1, 1e2, 1e3, 1e4};\n','		1e0, 1e1, 1e2, 1e3, 1e4,\n		};\n'))
