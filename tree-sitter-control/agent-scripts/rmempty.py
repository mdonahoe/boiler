import sys,re,os,subprocess
sys.path.insert(0,'.')
from size import count_code_lines
W='../workspace/'
fs=[f for f in subprocess.check_output(['git','-C',W,'ls-files','lib'],text=True).split() if os.path.exists(W+f)]
al='\n'.join(open(W+f).read() for f in fs)
for f in fs:
    n=count_code_lines(W+f);b=os.path.basename(f)
    if n==0:
        inc=re.search(r'#\s*include\s*"[^"]*\b'+re.escape(b)+'"',al)
        print(f,'included' if inc else 'rm')
        if not inc: os.remove(W+f)
    elif n<8: print(f,n)
