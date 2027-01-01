# from w2 -> workspace
W=../../workspace
D="-DPROGRAM= -DCONF_HOSTTYPE= -DCONF_OSTYPE= -DCONF_MACHTYPE= -DCONF_VENDOR= -DPACKAGE= -DSHELL -DHAVE_CONFIG_H -I. -Iinclude -Ilib -Ibuiltins"
{ for f in $(cat ../srcs) y.tab.c syntax.c builtins/mkbuiltins.c mksyntax.c support/signames.c support/mksignames.c; do echo $f; gcc -MM $D $f 2>/dev/null; gcc -MM -DBUILDTOOL $D $f 2>/dev/null; done | tr ' \\' '\n\n' | grep '\.[ch]$' | sed 's,^\./,,;:a;s,[^/]*/\.\./,,;ta'; echo Makefile builtins/Makefile parse.y patchlevel.h support/mkversion.sh .gitignore| tr ' ' '\n'; ls builtins/*.def; } | sort -u > ../used
cd $W; git ls-files | sort > ../tools/tracked
comm -12 ../tools/used ../tools/tracked | grep -v '^y.tab\|^.gitignore' > ../tools/keep
comm -13 ../tools/keep ../tools/tracked | xargs rm -f
while read f; do [ -e $f ] && cp ../tools/w2/$f $f; done < ../tools/keep
git add -u; wc -l < ../tools/keep
