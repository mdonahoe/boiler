#!/bin/sh
# jq is normally built with autotools. This short makefile builds the same
# program, without the optional regular expression library.
cat > Makefile <<'E'
CC = gcc
CFLAGS = -O1 -D_GNU_SOURCE -DIEEE_8087=1 -DUSE_DECNUM=1 -DHAVE_ISATTY=1 -DHAVE_MEMMEM=1 \
	-DHAVE_ALLOCA_H=1 -DHAVE_PTHREAD=1 -DHAVE_PTHREAD_KEY_CREATE=1 -DHAVE_PTHREAD_ONCE=1 \
	-DHAVE_ATEXIT=1 -DHAVE_STRPTIME=1 -DHAVE_TIMEGM=1 -DHAVE_GMTIME_R=1 -DHAVE_LOCALTIME_R=1 \
	-DHAVE_TM_TM_GMT_OFF=1 -DHAVE_SETLOCALE=1 -DHAVE_SETENV=1 -DDECLITEND=1 -I. -Isrc -Ivendor -Ivendor/decNumber
SOURCES = src/builtin.c src/bytecode.c src/compile.c src/execute.c src/jv.c src/jv_alloc.c \
	src/jv_aux.c src/jv_dtoa.c src/jv_dtoa_tsd.c src/jv_file.c src/jv_parse.c src/jv_print.c \
	src/jv_unicode.c src/lexer.c src/jq_test.c src/linker.c src/locfile.c src/main.c src/parser.c src/util.c \
	vendor/decNumber/decContext.c vendor/decNumber/decNumber.c
OBJECTS = $(SOURCES:.c=.o)
HEADERS = $(wildcard src/*.h vendor/decNumber/*.h)

jq: $(OBJECTS)
	$(CC) $(CFLAGS) -o jq $(OBJECTS) -lm -lpthread

%.o: %.c $(HEADERS)
	$(CC) $(CFLAGS) -c -o $@ $<

# Use the generated parser and lexer that come with jq.
%.c: %.y
%.c: %.l

src/main.o: src/version.h src/config_opts.inc
src/builtin.o: src/builtin.inc

src/version.h:
	echo '#define JQ_VERSION "1.8.1"' > $@

src/config_opts.inc:
	echo '#define JQ_CONFIG ""' > $@

src/builtin.inc: src/builtin.jq
	od -v -A n -t u1 src/builtin.jq | sed 's/\([0-9]\)\( \|$$\)/\1,\2/g' > $@
E
