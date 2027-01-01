import re,glob,subprocess
for f in subprocess.check_output(['git','ls-files']).decode().split():
    if not f.endswith('.c'): continue
    t=open(f).read()
    n=1
    while n:
        t,n=re.subn(r'(?m)^([ \t]*(?:\} *)?(?:else\b|if\b|for\b|while\b)[^\n{;]*(?:;[^\n{;]*;[^\n{;]*)?)\{([ \t]*(?://[^\n]*)?)\n((?:[ \t]*//[^\n]*\n)*)([ \t]*(?!if\b|for\b|while\b|else\b|case\b|jv \w+ =|int )[^\n{}]*;[ \t]*(?://[^\n]*)?)\n[ \t]*\}([ \t]*(?://[^\n]*)?\n)',r'\1\2\n\3\4\n',t)
    open(f,'w').write(t)
