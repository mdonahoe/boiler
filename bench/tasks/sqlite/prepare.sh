#!/bin/sh
# A short Makefile in place of running ./configure, whose output has absolute
# paths and depends on the machine. main.mk is meant to be used like this.
cat > Makefile <<'EOF'
TOP = .
PACKAGE_VERSION = 3.50.4
CC = gcc
CFLAGS = -O1
CFLAGS.core = -DSQLITE_THREADSAFE=0
OPT_FEATURE_FLAGS = -DSQLITE_OMIT_LOAD_EXTENSION
LDFLAGS.math = -lm
USE_AMALGAMATION = 0
include main.mk
EOF
cat > sqlite_cfg.h <<'EOF'
#define HAVE_STDINT_H 1
#define HAVE_INTTYPES_H 1
#define HAVE_USLEEP 1
EOF
