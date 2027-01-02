#!/bin/sh
# One makefile at the top that builds the unix port. It leaves out the optional libraries, which
# aren't in the repository, the modules written in Python, and a compiler plugin that is used only
# on machines that have gcc's plugin headers. The version is fixed: it would come from git and the date.
cat > Makefile <<'E'
export COPT = -O1
export CFLAGS_EXTRA = -Wno-error
export MICROPY_GIT_TAG = v1.30.0
export MICROPY_GIT_HASH = f96cd97824
export SOURCE_DATE_EPOCH = 1700000000

SETTINGS = VARIANT=standard FROZEN_MANIFEST= MICROPY_PY_SSL=0 MICROPY_PY_BTREE=0 MICROPY_PY_FFI=0 \
	MICROPY_USE_COMPILER_PLUGIN=none

micropython:
	$(MAKE) -C ports/unix $(SETTINGS)

clean:
	$(MAKE) -C ports/unix $(SETTINGS) clean

.PHONY: micropython clean
E
