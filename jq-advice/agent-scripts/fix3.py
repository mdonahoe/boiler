exec(open('../tools/fix1.py').read().split("sub('src/main.c'")[0])
sub('src/jv.c',('static decContext* tsd_dec_ctx_get','#define DEC_CONTEXT() tsd_dec_ctx_get()\n\nstatic decContext* tsd_dec_ctx_get'),('*ctx = tsd_dec_ctx_get()','*ctx = DEC_CONTEXT()'))
sub('src/jv_parse.c',('return make_error("','value = make_error("'))
p=open('src/jv_parse.c').read()
i=p.index('  if (msg == OK) {'); p=p[:i]+'''  if (msg == OK)
    return value;
  else if (msg)
    value = make_error("%s at line %d, column %d", msg, line, column);
  else if (curr_buf_is_partial)
    // need another buffer
    return value;
  else {
    // at EOF
    if (st != JV_PARSER_NORMAL)
      value = make_error("Unfinished string at EOF at line %d, column %d", line, column);
    else if ((msg = check_literal()))
      value = make_error("%s at EOF at line %d, column %d", msg, line, column);
    else if (stackpos != 0)
      value = make_error("Unfinished JSON term at EOF at line %d, column %d", line, column);
    // p->next is either invalid (nothing here, but no syntax error)
    // or valid (this is the value). either way it's the thing to return
    else
      value = next;
    next = jv_invalid();
  }
    return value;
}
'''
p=p.replace('    // need another buffer\n    return value;','    // need another buffer\n    return jv_invalid();').replace('    else if ((msg = ','    else\n    if ((msg = ').replace('    else if (stackpos','    else\n    if (stackpos')
open('src/jv_parse.c','w').write(p)
m=open('src/main.c').read(); i=m.index('    while (')
open('src/main.c','w').write(m[:i]+'''    while (
           (jv_is_valid((value = jq_util_input_next_input())) || jv_invalid_has_msg(value))) {
      if (jv_is_valid(value)) {
        process(value);
        continue;
      }

      // Parse error
      jv msg = jv_invalid_get_msg(value);
        ret = JQ_ERROR_UNKNOWN;
        fprintf(stderr, "jq: parse error: %s\\n", jv_string_value(msg));
        break;
    }
    exit(ret);
}
''')
open('src/jv_dtoa.c','w').write('''#include "jv_dtoa.h"

typedef unsigned ULong;
typedef union { double d; ULong L[2]; } U;
#define word0(x) (x)->L[1]
#define dval(x) (x)->d
#define Exp_shift1 20
#define Bias 1023
#define Sign_bit 0x80000000

 static double
tens[] = {
		1e0, 1e1, 1e2, 1e3, 1e4};

 static double
bigtens[] = { 1e16, 1e32, 1e64, 1e128, 1e256 };

''')
