# usage: build2.sh outfile extra-cflags ; run in tree
out=$1; shift
D='-DPROGRAM="bash" -DCONF_HOSTTYPE="x86_64" -DCONF_OSTYPE="linux-gnu" -DCONF_MACHTYPE="x86_64-pc-linux-gnu" -DCONF_VENDOR="pc" -DLOCALEDIR="/usr/local/share/locale" -DPACKAGE="bash" -DSHELL -DHAVE_CONFIG_H -I. -Iinclude -Ilib -Ibuiltins -Ilib/sh -Ilib/glob'
mkdir -p .o
gcc $D -w -o builtins/mkbuiltins builtins/mkbuiltins.c || exit 1
(cd builtins; for d in *.def; do ./mkbuiltins -D . $d & done; wait; ./mkbuiltins -externfile builtext.h -structfile builtins.c -noproduction -D . *.def) || exit 1
[ -f parse.y ] && yacc -d parse.y 2>/dev/null
rm -f .o/*.o .o/err
ls $(cat ../srcs) 2>/dev/null | xargs -P 6 -I{} sh -c 'o=.o/$(echo {}|tr / _).o; gcc '"$(printf '%s' "$D"|sed 's/"/\\"/g')"' -w '"$*"' -c {} -o $o 2>>.o/err'
gcc $* -o $out .o/*.o 2>.o/lderr
