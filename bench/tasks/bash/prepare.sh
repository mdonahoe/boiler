#!/bin/sh
# The example was configured on another machine, so its makefiles hold absolute
# paths. Make them relative, so that it builds in any directory.
grep -rl /home/bot/boiler . | while read -r file; do
  up=$(dirname "$file" | sed 's#^\./*##; s#[^/][^/]*#..#g')
  sed -i "s#/home/bot/boiler/example_repos/bash/before#${up:-.}#g" "$file"
done
rm -rf .boil
