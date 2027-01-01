o=r'''#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <stdarg.h>

#include "jv.h"
#include "jv_unicode.h"

#define KIND_MASK   0xF

typedef enum {
  JVP_PAYLOAD_ALLOCATED = 0x80,
} payload_flags;

jv_kind jv_get_kind(jv x) {
  return x.kind_flags & KIND_MASK;
}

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

/*
 * Invalid objects, with optional error messages
 */

typedef struct {
  jv errmsg;
} jvp_invalid;

jv jv_invalid_with_msg(jv err) {
  jvp_invalid* i = malloc(sizeof(jvp_invalid));
  i->errmsg = err;

  jv x = {JVP_PAYLOAD_ALLOCATED, 0, i};
  return x;
}

jv jv_invalid(void) {
  return JV_INVALID;
}

jv jv_invalid_get_msg(jv inv) {
    return ((jvp_invalid*)inv.ptr)->errmsg;
}

int jv_invalid_has_msg(jv inv) {
  return inv.kind_flags == JVP_PAYLOAD_ALLOCATED;
}

/*
 * Numbers
 */
'''
