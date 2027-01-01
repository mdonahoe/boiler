python3 ../tools/check.py --clean 2>&1| grep 'error\|pass\|FAIL\|undef' | head -4|cut -c1-200 > ../tools/o; cat ../tools/o
python3 ../tools/valid.py && grep -q '^452 of 452' ../tools/o && git add -u && git commit -qm "$1" && echo OK
