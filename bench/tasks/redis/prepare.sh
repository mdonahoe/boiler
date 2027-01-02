#!/bin/sh
# One short makefile in place of the original ones, which build the server and its bundled
# libraries in several steps, look for optional libraries, and put the build's date, host and
# git commit in the program. It compiles the same files with the same definitions, with the
# C library's allocator instead of jemalloc.
cat > Makefile <<'E'
CC = gcc
CFLAGS = -O1
LDFLAGS = -rdynamic
LDLIBS = -lm -ldl -lrt -lpthread

SERVER = threads_mngr memory_prefetch adlist quicklist ae anet dict ebuckets eventnotifier iothread mstr \
	hash_entry set_entry kvstore fwtree estore server sds zmalloc lzf_c lzf_d lzf_d_2 pqsort zipmap sha1 \
	ziplist release networking util object db replication rdb t_string t_list t_set t_zset zset_btree \
	t_hash bless t_array sparsearray config aof pubsub multi debug sort intset syncio cluster cluster_asm \
	cluster_legacy cluster_slot_stats crc16 endianconv slowlog eval bio rio rand memtest syscheck crcspeed \
	crccombine crc64 bitops bitroar sentinel notify setproctitle blocked hyperloglog latency sparkline \
	redis-check-rdb redis-check-aof geo lazyfree module evict expire geohash geohash_helper childinfo \
	defrag siphash rax t_stream listpack localtime lolwut lolwut5 lolwut6 lolwut8 acl tracking socket tls \
	sha256 timeout setcpuaffinity monotonic mt19937-64 resp_parser call_reply script_lua script functions \
	function_lua commands strl connection unix logreqres keymeta chk hotkeys gcra vector \
	fast_float_strtod client_comp
VECTOR_SETS = hnsw vset vset_config
HIREDIS = alloc net hiredis sds async read sockcompat
LUA = lapi lcode ldebug ldo ldump lfunc lgc llex lmem lobject lopcodes lparser lstate lstring ltable ltm \
	lundump lvm lzio strbuf fpconv lauxlib lbaselib ldblib liolib lmathlib loslib ltablib lstrlib loadlib \
	linit lua_cjson lua_struct lua_cmsgpack lua_bit
TRE = regcomp regerror regexec tre-ast tre-compile tre-filter tre-match-backtrack tre-match-parallel \
	tre-mem tre-parse tre-stack xmalloc
ROARING = isadetection array_util bitset_util art/art bitset containers/array containers/bitset \
	containers/containers containers/convert containers/mixed_intersection containers/mixed_union \
	containers/mixed_equal containers/mixed_subset containers/mixed_negation containers/mixed_xor \
	containers/mixed_andnot containers/run memory roaring roaring64 roaring_priority_queue roaring_array

OBJECTS = $(SERVER:%=src/%.o) $(VECTOR_SETS:%=modules/vector-sets/%.o) $(HIREDIS:%=deps/hiredis/%.o) \
	$(LUA:%=deps/lua/src/%.o) $(TRE:%=deps/tre/lib/%.o) $(ROARING:%=deps/croaring/src/%.o) \
	deps/hdr_histogram/hdr_histogram.o deps/fpconv/fpconv_dtoa.o deps/xxhash/xxhash.o

redis-server: $(OBJECTS)
	$(CC) $(LDFLAGS) -o $@ $(OBJECTS) $(LDLIBS)

%.o: %.c Makefile
	$(CC) $(CFLAGS) $(FLAGS) -MMD -MP -c -o $@ $<

src/%.o modules/vector-sets/%.o: FLAGS = -DREDIS_STATIC='' -DINCLUDE_VEC_SETS=1 -Ideps/hiredis -Ideps/linenoise \
	-Ideps/lua/src -Ideps/hdr_histogram -Ideps/fpconv -Ideps/xxhash -Ideps/croaring/include
deps/lua/src/%.o: FLAGS = -DLUA_ANSI -DENABLE_CJSON_GLOBAL -DREDIS_STATIC='' -DLUA_USE_MKSTEMP
deps/tre/lib/%.o: FLAGS = -DTRE_REGEX_T_FIELD=value -Ideps/tre/local_includes -Ideps/tre/lib
deps/croaring/src/%.o: FLAGS = -DROARING_DISABLE_X64=1 -DDISABLENEON=1 -Ideps/croaring/include -Ideps/croaring/src
deps/hdr_histogram/%.o: FLAGS = -DHDR_MALLOC_INCLUDE='"hdr_redis_malloc.h"'

-include $(OBJECTS:.o=.d)
E
# What src/mkreleasehdr.sh would write, but the same each time.
cat > src/release.h <<'E'
#define REDIS_GIT_SHA1 "00000000"
#define REDIS_GIT_DIRTY "0"
#define REDIS_BUILD_ID "0"
#include "version.h"
#define REDIS_BUILD_ID_RAW REDIS_VERSION REDIS_BUILD_ID REDIS_GIT_DIRTY REDIS_GIT_SHA1
E
