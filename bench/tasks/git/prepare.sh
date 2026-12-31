#!/bin/sh
# Build without optional libraries, so that the task works on most machines.
cat > config.mak <<'EOF'
NO_CURL = 1
NO_EXPAT = 1
NO_GETTEXT = 1
NO_OPENSSL = 1
NO_PERL = 1
NO_PYTHON = 1
NO_TCLTK = 1
NO_INSTALL_HARDLINKS = 1
CFLAGS = -O1
EOF
# Without this file, the version would be taken from the enclosing repository.
echo v2.52.0 > version
