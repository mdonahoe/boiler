cd ../a
git clean -fdxq
rm -rf lib/malloc bashline.c bashhist.c pcomplete.c pcomplib.c bracecomp.c braces.c alias.c array.c arrayfunc.c assoc.c nojobs.c parse.y
for b in alias bind caller complete enable fc fg_bg getopts hash help history jobs mapfile pushd suspend times ulimit; do rm -f builtins/$b.def; done
find lib/readline -name '*.c' -delete; rm -f lib/readline/Makefile
make -j4 bash > ../a.log 2>&1; grep -E '\*\*\*|No rule| error:|No such' ../a.log | sort | uniq -c | head -30
