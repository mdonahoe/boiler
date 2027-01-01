cat > Makefile <<'E'
CFLAGS = -O1 -DIEEE_8087=1 -I. -Isrc -Ivendor
SOURCES = src/jv.c \
	src/jv_dtoa.c src/jv_parse.c src/jv_print.c \
	src/jv_unicode.c src/main.c src/util.c \
	vendor/decNumber/decContext.c vendor/decNumber/decNumber.c
jq: $(SOURCES)
	$(CC) $(CFLAGS) -o jq $(SOURCES)
E
cat > src/main.c <<'E'
#include "jv.h"
#include "util.h"
int main(int argc, char* argv[]) {
  int ret = 0;
    jv value;
    while (jv_is_valid((value = jq_util_input_next_input())) || jv_invalid_has_msg(value)) {
      if (jv_is_valid(value)) {
      jv_dump(value, 0);
      fwrite("\n", 1, 1, stdout);
        continue;
      }
        ret = 5;
        fprintf(stderr, "jq: parse error: %s\n", jv_string_value(value));
        break;
    }
    exit(ret);
}
E
cat > src/util.h <<'E'
jv jq_util_input_next_input();
E
cat > src/util.c <<'E'
#include <string.h>
#include "util.h"
E
cat > src/jv_unicode.h <<'E'
const char* jvp_utf8_next(const char* in, const char* end, int* codepoint);
E
cat > src/jv.h <<'E'
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
typedef enum {
  JV_KIND_INVALID,
  JV_KIND_NULL,
  JV_KIND_FALSE,
  JV_KIND_TRUE,
  JV_KIND_NUMBER,
  JV_KIND_STRING,
  JV_KIND_ARRAY,
  JV_KIND_OBJECT
} jv_kind;
typedef struct {
  int kind_flags;
  int size;
    void* ptr;
} jv;
E
cat > vendor/decNumber/decContext.c <<'E'
#include "decNumberLocal.h"
const uInt DECPOWERS[10]={1, 10, 100, 1000, 10000, 100000, 1000000,
                          10000000, 100000000, 1000000000};
E
cat > vendor/decNumber/decNumberLocal.h <<'E'
  #include "decNumber.h"
  #define Int    int32_t
  #define uInt   uint32_t
  extern const uInt   DECPOWERS[10];
  #define TODIGIT(u, cut, c, pow) {       \
    *(c)='0';                             \
    pow=DECPOWERS[cut]*2;                 \
    if ((u)>pow) {                        \
      pow*=4;                             \
      if ((u)>=pow) {(u)-=pow; *(c)+=8;}  \
      pow/=2;                             \
      if ((u)>=pow) {(u)-=pow; *(c)+=4;}  \
      pow/=2;                             \
      }                                   \
    if ((u)>=pow) {(u)-=pow; *(c)+=2;}    \
    pow/=2;                               \
    if ((u)>=pow) {(u)-=pow; *(c)+=1;}    \
    }
E
cat > vendor/decNumber/decNumber.h <<'E'
    #include <stdint.h>
  #define DECNEG    0x80
  #define DECINF    0x40
  #define DECNAN    0x20
  typedef struct {
    int32_t digits;
    int32_t exponent;
    uint8_t bits;
    char lsu[];
    } decNumber;
  decNumber * decNumberFromString(decNumber *, const char *);
E
cat > vendor/decNumber/decNumber.c <<'E'
#include "decNumberLocal.h"
decNumber * decNumberFromString(decNumber *dn, const char chars[]
                                ) {
  Int   exponent=0;
  Int bits=0;
  Int   d=0;
  const char *dotchar=0;
  const char *cfirst=chars;
  const char *last=0;
  const char *c;
  char  *up;
  Int  status=0;
  do {
    for (c=chars;; c++) {
      if (*c>='0' && *c<='9') {
        last=c;
        d++;
        continue;
        }
      if (*c=='.' && dotchar==0) {
        dotchar=c;
        if (c==cfirst) cfirst++;
        continue;}
      if (c==chars) {
        if (*c=='-') {
          cfirst++;
          bits=DECNEG;
          continue;}
        if (*c=='+') {
          cfirst++;
          continue;}
        }
      break;
      }
    if (last==0) {
      status=1;
      if (dotchar!=0) break;
      if (!strcasecmp(c, "infinity")
       || !strcasecmp(c, "inf")) {
        dn->bits=bits | DECINF;
        status=0;
        break;
        }
      dn->bits=DECNAN;
      if (*c=='s' || *c=='S') c++;
      if (*c!='n' && *c!='N') break;
      c++;
      if (*c!='a' && *c!='A') break;
      c++;
      if (*c!='n' && *c!='N') break;
      c++;
      for (cfirst=c; *cfirst=='0';) cfirst++;
      if (*cfirst=='\0') status=0;
      break;
      }
     else if (*c!='\0') {
      Int nege;
      const char *firstexp;
      status=1;
      uInt expa=0;
      if (*c!='e' && *c!='E') break;
      nege=0;
      c++;
      if (*c=='-') {nege=1; c++;}
       else if (*c=='+') c++;
      if (*c=='\0') break;
      for (; *c=='0' && *(c+1)!='\0';) c++;
      firstexp=c;
      for (; ;c++) {
        if (*c<'0' || *c>'9') break;
        expa=expa*10+*c-'0';
        }
      if (*c!='\0') break;
      if (c>=firstexp+9+1) {
        if (c>firstexp+9+1 || *firstexp>'1') expa=1999999998;
        }
      exponent=(Int)expa;
      if (nege) exponent=-exponent;
      status=0;
      }
    if (*cfirst=='0') {
      for (c=cfirst; c<last; c++, cfirst++) {
        if (*c=='.') continue;
        if (*c!='0') break;
        d--;
        }
      }
    if (dotchar!=0 && dotchar<last)
      exponent-=(last-dotchar);
    up=dn->lsu;
    for (c=last; c>=cfirst; c--) {
      if (*c=='.') continue;
      *up=*c-'0';
      up++;
      }
    dn->bits=bits;
    dn->exponent=exponent;
    dn->digits=d;
    } while(0);
  if (status!=0)
    return 0;
  return dn;
  }
void decToString(const decNumber *dn, char *string) {
  Int exp=dn->exponent;
  Int e;
  Int pre;
  Int cut;
  char *c=string;
  const char *up=dn->lsu+dn->digits-1;
  uInt u, pow;
  if (dn->bits) {
    *c='-';
    c++;
    }
  pre=dn->digits+exp;
  e=0;
  if ((exp>0) || (pre<-5)) {
    e=exp+dn->digits-1;
    pre=1;
    }
  if (pre>0) {
    for (; pre>0; pre--, c++, up--) {
      u=*up;
      TODIGIT(u, 0, c, pow);
      }
    if (up>=dn->lsu) {
      *c='.'; c++;
      }
    }
   else {
    *c='0'; c++;
    *c='.'; c++;
    for (; pre<0; pre++, c++) *c='0';
    }
    for (;up>=dn->lsu; up--, c++) {
      u=*up;
      TODIGIT(u, 0, c, pow);
      }
  if (e!=0) {
    Int had=0;
    *c='E'; c++;
    *c='+'; c++;
    u=e;
    if (e<0) {
      *(c-1)='-';
      u=-e;
      }
    for (cut=9; cut>=0; cut--) {
      TODIGIT(u, cut, c, pow);
      if (*c=='0' && !had) continue;
      had=1;
      c++;
      }
    }
  *c='\0';
  }
E
python3 - <<'E'
p='vendor/decNumber/decNumber.c'; s=open(p).read()
def r(a,b,n=None):
    global s
    assert a in s,a
    s=s.replace(a,b)
r('''!strcasecmp(c, "infinity")''','''decBiStr(c, "infinity", "INFINITY")''')
r('''!strcasecmp(c, "inf")''','''decBiStr(c, "inf", "INF")''')
r("expa=expa*10+*c-'0';","expa=X10(expa)+(Int)*c-(Int)'0';")
r("expa=1999999998","expa=DECNUMMAXE*2")
r("char  *up;","Unit  *up;"); r("status=1;","status=c;")
r("const char *up=dn->lsu+dn->digits-1;","const Unit *up=dn->lsu+(dn->digits);")
r("if (dn->bits) {","if (decNumberIsNegative(dn)) {")
r("if (*c=='s' || *c=='S') c++;","if (*c=='s' || *c=='S') {\n        c++;\n        }")
r("if (*cfirst=='\\0') status=0;","if (*cfirst=='\\0') {\n        status=0;\n        }")
r("bits=DECNEG;\n          continue;}","bits=DECNEG;\n          continue;}")
a=s.index("  if (pre>0) {"); b=s.index("  if (e!=0) {")
L='''      up--;
      u=*up;
      TODIGIT(u, cut, c, pow);
      }
'''
s=s[:a]+'''  cut=0;
  if (pre>0) {
    Int n=pre;
    for (; pre>0; pre--, c++) {
'''+L+'''    if (n<dn->digits) {
      *c='.'; c++;
      for (;; c++) {
      if (up==dn->lsu) break;
'''+L+'''      }
    }
   else {
    *c='0'; c++;
    *c='.'; c++;
    for (; pre<0; pre++, c++) *c='0';
    for (; ; c++) {
      if (up==dn->lsu) break;
'''+L+'''    }
'''+s[b:]
# move cut=0 before pre
s=s.replace("  cut=0;\n  if (pre>0)","  if (pre>0)").replace("  pre=dn->digits+exp;","  cut=0;\n  pre=dn->digits+exp;")
s=s.replace("                                ) {","                                ) {")
s+='''Int decBiStr(const char *targ, const char *str1, const char *str2) {
  for (;;targ++, str1++, str2++) {
    if (*targ!=*str1 && *targ!=*str2) return 0;
    if (*targ=='\\0') break;
    }
  return 1;
  }
'''
s=s.replace("Int decBiStr(const char *targ","Flag decBiStr(const char *targ").replace("Int nege;","Flag nege;").replace("Int had=0","Flag had=0").replace("Int bits=0","uByte bits=0").replace("  Int  status=0;","  uInt  status=0;").replace("const char *dotchar=0;","const char *dotchar=NULL;").replace("const char *last=0;","const char *last=NULL;").replace("dotchar==0","dotchar==NULL").replace("dotchar!=0","dotchar!=NULL").replace("last==0","last==NULL")
s=s.replace("Flag ","Int ").replace("uByte ","Int ") if 0 else s
open(p,'w').write(s)
p='vendor/decNumber/decNumber.h'; s=open(p).read()
s=s.replace("  typedef struct","    #define decNumberUnit uint8_t\n  typedef struct").replace("char lsu[]","decNumberUnit lsu[]").replace("  decNumber * decNumberF","  decNumber * decNumberF")+'''  #define decNumberIsNaN(dn)       (((dn)->bits&(DECNAN))!=0)
  #define decNumberIsNegative(dn)  (((dn)->bits&DECNEG)!=0)
  #define decNumberIsInfinite(dn)  (((dn)->bits&DECINF)!=0)
'''
open(p,'w').write(s)
p='vendor/decNumber/decNumberLocal.h'; s=open(p).read()
s=s.replace('  #include "decNumber.h"\n  #define Int','''  #include <stdlib.h>
  #define Flag   uint8_t
  #define uByte  uint8_t
  #define Int''').replace("  extern","  #define Unit   decNumberUnit\n  extern",1)
s=s.replace("  #define TODIGIT","  #define X10(i)  (((i)<<1)+((i)<<3))\n  #define DECNUMMAXE 999999999\n  #define TODIGIT")
open(p,'w').write(s)
for p in ('vendor/decNumber/decNumber.c','vendor/decNumber/decContext.c'):
    s=open(p).read(); s='#include "decNumber.h"\n'+s if p.endswith('r.c') else '#include <stdint.h>\n'+s
    open(p,'w').write(s)
E
cat > src/jv_unicode.c <<'E'
#include "jv_utf8_tables.h"
const char* jvp_utf8_next(const char* in, const char* end, int* codepoint_ret) {
  if (in == end) {
    return 0;
  }
  int codepoint = -1;
  unsigned char first = (unsigned char)in[0];
  int length = utf8_coding_length[first];
  if (length == 0 || length == UTF8_CONTINUATION_BYTE) {
    length = 1;
  } else if (in + length > end) {
    length = end - in;
  } else {
    codepoint = ((unsigned)in[0]) & utf8_coding_bits[first];
    for (int i=1; i<length; i++) {
      unsigned ch = (unsigned char)in[i];
      if (utf8_coding_length[ch] != UTF8_CONTINUATION_BYTE){
        codepoint = -1;
        length = i;
        break;
      }
      codepoint = (codepoint << 6) | (ch & 0x3f);
    }
    if (codepoint < utf8_first_codepoint[length]) {
      codepoint = -1;
    }
    if (0xD800 <= codepoint && codepoint <= 0xDFFF) {
      codepoint = -1;
    }
    if (codepoint > 0x10FFFF) {
      codepoint = -1;
    }
  }
  *codepoint_ret = codepoint;
  return in + length;
}
int jvp_utf8_encode(int codepoint, char* out) {
  char* start = out;
  if (codepoint <= 0x7F) {
    *out++ = codepoint;
  } else if (codepoint <= 0x7FF) {
    *out++ = 0xC0 + ((codepoint & 0x7C0) >> 6);
    *out++ = 0x80 + ((codepoint & 0x03F));
  } else if(codepoint <= 0xFFFF) {
    *out++ = 0xE0 + ((codepoint & 0xF000) >> 12);
    *out++ = 0x80 + ((codepoint & 0x0FC0) >> 6);
    *out++ = 0x80 + ((codepoint & 0x003F));
  } else {
    *out++ = 0xF0 + ((codepoint & 0x1C0000) >> 18);
    *out++ = 0x80 + ((codepoint & 0x03F000) >> 12);
    *out++ = 0x80 + ((codepoint & 0x000FC0) >> 6);
    *out++ = 0x80 + ((codepoint & 0x00003F));
  }
  return out - start;
}
E
cat > src/jv.h <<'E'
#include <stdio.h>
typedef enum {
  JV_KIND_INVALID,
  JV_KIND_NULL,
  JV_KIND_FALSE,
  JV_KIND_TRUE,
  JV_KIND_NUMBER,
  JV_KIND_STRING,
  JV_KIND_ARRAY,
  JV_KIND_OBJECT
} jv_kind;
typedef struct {
  unsigned char kind_flags;
  int size;
  union {
    struct jv_refcnt* ptr;
    double number;
  } u;
} jv;
jv jv_invalid(void);
jv jv_invalid_with_msg(jv);
jv jv_null(void);
jv jv_true(void);
jv jv_false(void);
jv jv_number(double);
jv jv_number_with_literal(const char*);
const char* jv_number_get_literal(jv);
jv jv_array(void);
jv jv_array_get(jv, int);
jv jv_array_append(jv, jv);
jv jv_string(const char*, int);
const char* jv_string_value(jv);
jv jv_object(void);
jv jv_object_set(jv object, jv key, jv value);
jv jv_object_iter_key(jv, int);
jv jv_object_iter_value(jv, int);
jv jv_parser_next(struct jv_parser*);
E
cat > src/jv.c <<'E'
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include "jv.h"
#include "jv_unicode.h"
const jv JV_NULL = {JV_KIND_NULL};
const jv JV_INVALID = {JV_KIND_INVALID};
const jv JV_FALSE = {JV_KIND_FALSE};
const jv JV_TRUE = {JV_KIND_TRUE};
jv jv_true(void) {
  return JV_TRUE;
}
jv jv_false(void) {
  return JV_FALSE;
}
jv jv_null(void) {
  return JV_NULL;
}
jv jv_invalid(void) {
  return JV_INVALID;
}
#include "decNumber/decNumber.h"
typedef struct {
  double num_double;
  char * literal_data;
  decNumber num_decimal;
} jvp_literal_number;
jv jv_literal(const char * literal) {
}
typedef struct {
  int alloc_length;
  jv elements[];
} jvp_array;
static jvp_array* jvp_array_ptr(jv a) {
  return (jvp_array*)a.u.ptr;
}
static jvp_array* jvp_array_alloc(unsigned size) {
  jvp_array* a = malloc(sizeof(jvp_array) + sizeof(jv) * size);
  a->alloc_length = size;
  return a;
}
E
sed -i 's/^Flag decBiStr/decBiStr/' vendor/decNumber/decNumber.c
cat > Makefile <<'E'
CFLAGS = \
	-Ivendor
SOURCES = src/jv.c \
	src/jv_dtoa.c src/jv_parse.c src/jv_print.c \
	src/jv_unicode.c src/main.c src/util.c \
	vendor/decNumber/decContext.c vendor/decNumber/decNumber.c
OBJECTS = $(SOURCES:.c=.o)
jq: $(OBJECTS)
	$(CC) -o jq $(OBJECTS)
E
cat > src/main.c <<'E'
#include "jv.h"
#include "util.h"
int main(int argc, char* argv[]) {
  int ret = 0;
    jv value;
    while ((jv_is_valid((value = jq_util_input_next_input())) || jv_invalid_has_msg(value))) {
      if (jv_is_valid(value)) {
      jv_dump(value);
      fwrite("\n", 1, 1, stdout);
        continue;
      }
        ret = 5;
        fprintf(stderr, "jq: parse error: %s\n", value.ptr);
        break;
    }
    exit(ret);
}
E
cat > src/jv.h <<'E'
#include <stdio.h>
typedef enum {
  JV_KIND_INVALID,
  JV_KIND_NULL,
  JV_KIND_FALSE,
  JV_KIND_TRUE,
  JV_KIND_NUMBER,
  JV_KIND_STRING,
  JV_KIND_ARRAY,
  JV_KIND_OBJECT
} jv_kind;
typedef struct {
  unsigned char kind_flags;
  int size;
    struct jv_refcnt* ptr;
    double number;
} jv;
static int jv_is_valid(jv x) { return x.kind_flags != JV_KIND_INVALID; }
jv jv_invalid(void);
jv jv_null(void);
jv jv_true(void);
jv jv_false(void);
jv jv_number(double);
jv jv_literal(const char*);
jv jv_array(void);
jv jv_array_get(jv, int);
jv jv_array_append(jv, jv);
jv jv_string(const char*, int);
jv jv_string_vfmt(const char*, va_list);
jv jv_object(void);
jv jv_object_set(jv object, jv key, jv value);
E
cat > src/jv.c <<'E'
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include <math.h>
#include "jv.h"
#include "jv_unicode.h"
const jv JV_NULL = {JV_KIND_NULL};
const jv JV_INVALID = {JV_KIND_INVALID};
const jv JV_FALSE = {JV_KIND_FALSE};
const jv JV_TRUE = {JV_KIND_TRUE};
jv jv_true(void) {
  return JV_TRUE;
}
jv jv_false(void) {
  return JV_FALSE;
}
jv jv_null(void) {
  return JV_NULL;
}
jv jv_invalid(void) {
  return JV_INVALID;
}
#include "decNumber/decNumber.h"
jv jv_literal(const char * literal) {
  decNumber *n = malloc(sizeof(decNumber) + strlen(literal));
  n = decNumberFromString(n, literal);
  if (!n) {
    return JV_INVALID;
  }
  if (decNumberIsNaN(n)) {
    return JV_NULL;
  }
  if (decNumberIsInfinite(n)) {
    return jv_number(decNumberIsNegative(n) ? -INFINITY : INFINITY);
  }
    int len = n->digits + 15;
    char *literal_data = malloc(len);
    decToString(n, literal_data);
  jv r = {JV_KIND_NUMBER, 0, literal_data};
  return r;
}
jv jv_number(double x) {
  jv j = {
    JV_KIND_NUMBER,
    0, 0, x
  };
  return j;
}
jv jv_array(void) {
  jv r = {JV_KIND_ARRAY};
  return r;
}
E
cat > src/jv.h <<'E'
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
typedef enum {
  JV_INVALID,
  JV_NULL,
  JV_FALSE,
  JV_TRUE,
  JV_NUMBER,
  JV_STRING,
  JV_ARRAY,
  JV_OBJECT
} jv_kind;
typedef struct {
  unsigned char kind;
  int size;
    struct jv_refcnt* ptr;
    double number;
} jv;
int jv_is_valid(jv);
jv jv_invalid(void);
jv jv_null(void);
jv jv_true(void);
jv jv_false(void);
jv jv_number(double);
jv jv_literal(const char*);
jv jv_array(void);
jv jv_array_append(jv, jv);
jv jv_string(const char*, int);
jv jv_object(void);
jv jv_object_set(jv object, jv key, jv value);
E
sed -i '/^int jv_is_valid/d' src/jv.h
cat > src/jv.c <<'E'
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include "jv.h"
#include "jv_unicode.h"
const jv NULL_ = {JV_NULL};
E
cat > src/jv.c <<'E'
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include "jv.h"
#include "jv_unicode.h"
jv VNULL = {JV_NULL};
jv INVALID = {JV_INVALID};
jv FALSE = {JV_FALSE};
jv TRUE = {JV_TRUE};
jv jv_true(void) {
  return TRUE;
}
jv jv_false(void) {
  return FALSE;
}
jv jv_null(void) {
  return VNULL;
}
jv jv_invalid(void) {
  return INVALID;
}
#include "decNumber/decNumber.h"
jv jv_literal(const char * literal) {
  decNumber* n = malloc(sizeof(decNumber) + strlen(literal));
  if (!decNumberFromString(n, literal)) {
    return INVALID;
  }
  if (decNumberIsNaN(n)) {
    return jv_null();
  }
  jv r = {JV_NUMBER, 0, 0, decNumberIsNegative(n)};
  if (!decNumberIsInfinite(n)) {
    r.ptr = malloc(n->digits + 15);
    decToString(n, r.ptr);
  }
  return r;
}
typedef struct {
  int alloc_length;
  jv elements[];
} jvp_array;
jvp_array* jvp_array_alloc(unsigned size) {
  jvp_array* a = malloc(sizeof(jvp_array) + sizeof(jv) * size);
  a->alloc_length = size;
  return a;
}
jv* jvp_write(jv* a) {
  jvp_array* array = a->ptr;
  int pos = a->size;
  if (pos == array->alloc_length) {
    jvp_array* new_array = jvp_array_alloc(pos*2);
    for (int j = 0; j < pos; j++) {
      new_array->elements[j] = array->elements[j];
    }
    a->ptr = new_array;
    array = new_array;
  }
  a->size = pos + 1;
  return &array->elements[pos];
}
jv jv_array(void) {
  jv r = {JV_ARRAY, 0, jvp_array_alloc(8)};
  return r;
}
jv jv_array_append(jv j, jv val) {
  *jvp_write(&j) = val;
  return j;
}
jv jv_string(const char* data, uint32_t length) {
  const char* end = data + length;
  const char* i = data;
  char* s = malloc(length * 3 + 1);
  char* out = s;
  int c = 0;
  while ((i = jvp_utf8_next(i, end, &c))) {
    if (c == -1) {
      c = 0xFFFD;
    }
    out += jvp_utf8_encode(c, out);
  }
  jv r = {JV_STRING, out - s, s};
  return r;
}
jv jv_object(void) {
  jv r = {JV_OBJECT, 0, jvp_array_alloc(8)};
  return r;
}
jv jv_object_set(jv object, jv key, jv value) {
  jv* slot = ((jvp_array*)object.ptr)->elements;
  for (int i=0; i<object.size; i+=2) {
    if (slot[i].size == key.size && memcmp(slot[i].ptr, key.ptr, key.size) == 0) {
      slot[i+1] = value;
      return object;
    }
  }
  *jvp_write(&object) = key;
  *jvp_write(&object) = value;
  return object;
}
E
cat > src/jv_print.c <<'E'
#include <float.h>
#include <string.h>
#include "jv.h"
#include "jv_dtoa.h"
#include "jv_unicode.h"
static void put_buf(const char *s, int len, FILE *fout) {
  fwrite(s, 1, len, fout);
}
static void put_char(char c, FILE* fout) {
  put_buf(&c, 1, fout);
}
static void put_str(const char* s, FILE* fout) {
  put_buf(s, strlen(s), fout);
}
static void put_indent(int n, FILE* fout) {
    put_char('\n', fout);
    n *= 2;
    while (n--)
      put_char(' ', fout);
}
static void jvp_dump_string(jv str, FILE* F) {
  const char* i = str.ptr;
  const char* end = i + str.size;
  const char* cstart;
  int c = 0;
  char buf[32];
  put_char('"', F);
  while ((i = jvp_utf8_next((cstart = i), end, &c))) {
    if (0x20 <= c && c <= 0x7E) {
      if (c == '"' || c == '\\') {
        put_char('\\', F);
      }
      put_char(c, F);
    } else if (c < 0x20 || c == 0x7F) {
      switch (c) {
      case '\b':
        put_str("\\b", F);
        break;
      default:
        snprintf(buf, sizeof(buf), "\\u%04x", c);
      put_str(buf, F);
      }
    } else {
        put_buf(cstart, i - cstart, F);
    }
  }
  put_char('"', F);
}
E
