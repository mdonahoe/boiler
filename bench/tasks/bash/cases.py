"""Cases for the bash task: short scripts, each run with -c and from a file, and random ones."""

import os
import random

PROGRAM = "bash"
BUILD = ["make", "-j4", "bash"]
MESSAGES = "any"
COPY = True

FIXED = {
    "echo": "echo hello world; echo -n a; echo b",
    "printf": r"printf '%s-%d-%05.2f\n' x 42 3.14159",
    "variables": 'a=1; b="two words"; echo "$a $b"; echo ${b}; unset a; echo "[$a]"',
    "quoting": r"""x=5; echo '$x' "$x" \$x "a\"b" $'t\tt'""",
    "defaults": 'echo ${u:-def}; echo ${u:=set}; echo $u; echo ${u:+alt}; echo ${#u}',
    "trimming": "f=/usr/lib/x.tar.gz; echo ${f##*/} ${f%.gz} ${f%%.*} ${f#*/}",
    "arithmetic": "x=7; echo $((x*3+1)) $((x%4)) $((x>5 && x<9)) $((2**10)); ((x++)); echo $x",
    "if": 'if [ 3 -gt 2 ]; then echo yes; elif true; then echo no; else echo never; fi',
    "test": '[ -d / ] && echo dir; [ -z "" ] && echo empty; test a != b && echo differ; [ 1 -eq 2 ] || echo ne',
    "for": "for i in a b c; do echo $i; done; for ((i=0;i<3;i++)); do echo $i; done",
    "while": "i=0; while [ $i -lt 5 ]; do i=$((i+1)); [ $i = 2 ] && continue; [ $i = 4 ] && break; echo $i; done",
    "until": "i=3; until [ $i -eq 0 ]; do echo $i; i=$((i-1)); done",
    "case": "for x in apple bob 42; do case $x in a*) echo A;; [0-9]*) echo num;; *) echo other;; esac; done",
    "functions": 'f() { local a=$1; echo "f:$a:$#"; return 3; }; f x y; echo $?',
    "recursion": 'fact() { if [ $1 -le 1 ]; then echo 1; else echo $(( $1 * $(fact $(($1-1))) )); fi; }; fact 6',
    "positional": 'set -- a "b c" d; echo $# "$2"; shift; echo "$@"; echo "$*"',
    "pipes": "printf 'b\\na\\nc\\n' | sort | head -2; echo x | cat | tr x y",
    "redirect": "echo one > f; echo two >> f; cat < f; cat nofile 2>/dev/null; echo $?",
    "heredoc": "v=5; cat <<EOF\nv is $v\nEOF\ncat <<'EOF'\nraw $v\nEOF",
    "substitution": 'echo "$(echo a; echo b)"; x=`echo tick`; echo $x',
    "read": 'printf "a b c\\nd\\n" | while read x rest; do echo "$x|$rest"; done',
    "subshell": "x=1; (x=2; echo $x); echo $x; { echo grouped; }",
    "status": "true; echo $?; false; echo $?; false || echo or; true && echo and; ! false; echo $?",
    "globs": "touch a1 a2 b1; echo a*; echo ?1; echo [ab]1; echo none*",
    "split": 'v="x  y z"; for w in $v; do echo $w; done; IFS=:; p="q:r"; for w in $p; do echo $w; done',
    "exit": "echo before; exit 7; echo after",
    "syntax error": "if then fi",
    "not found": "nosuchcommand_xyz; echo $?",
    "eval": 'c="echo evaluated"; eval "$c"; echo a; . ./lib.sh; echo $fromlib',
    "background": "sleep 0.1 & wait; echo waited",
    "echo escapes": r"echo -e 'a\tb\nc'; echo 'a\tb'",
    "printf reuse": r"printf '%s,' a b c; printf '\n%x %o %c %%\n' 255 8 zed; printf '%-5s|%5s|\n' ab cd",
    "printf var": "printf -v out '%03d' 7; echo $out",
    "assign many": "a=1 b=2; c=$a$b; echo $c; a+=x; echo $a",
    "temp env": "X=5 sh -c 'echo $X'; echo \"[$X]\"; export Y=6; sh -c 'echo $Y'",
    "readonly": "readonly r=1; echo $r; (r=2) 2>/dev/null; echo $?",
    "nested quotes": """echo "a $(echo "b $(echo 'c d')") e" """,
    "backslashes": r"""echo a\ b "c\\d" 'e\f' "g\h" """,
    "error if unset": "(echo ${zz:?missing}) 2>/dev/null; echo $?",
    "nested default": 'echo ${a:-${b:-c}}; b=1; echo ${a:-${b:-c}}; echo ${a-unset}; a=; echo "[${a-unset}]"',
    "trim quoted": 'v="*x*"; echo "${v#"*"}"; w=aXbXc; echo ${w#*X} ${w##*X} ${w%X*} ${w%%X*}',
    "length": 'v="hello world"; echo ${#v}; echo ${#}',
    "arith bases": "echo $((0x1f)) $((017)) $((2#101)) $((-7/2)) $((-7%3))",
    "arith bitops": "echo $((5&3)) $((5|3)) $((5^3)) $((~5)) $((1<<4)) $((256>>2)) $((!3))",
    "arith ternary": "x=3; echo $((x>2?10:20)) $((x=9, x+1)); echo $x; echo $((x+=2)) $((x--)) $x",
    "arith precedence": "echo $((2+3*4)) $(((2+3)*4)) $((10-2-3)) $((1||0&&0))",
    "arith div zero": "(echo $((1/0))) 2>/dev/null; echo $?",
    "elif chain": "x=3; if [ $x = 1 ]; then echo 1; elif [ $x = 2 ]; then echo 2; elif [ $x = 3 ]; then echo 3; fi",
    "if pipeline": "if echo abc | grep -q b; then echo found; fi; if ! false; then echo neg; fi",
    "test files": "echo hi > f; [ -f f ] && echo f; [ -s f ] && echo s; [ -e g ] || echo no; [ -r f ] && echo r; [ -x f ] || echo nx",
    "test strings": '[ "a b" = "a b" ] && echo eq; [ -n x ] && echo n; [ a \\< b ] && echo lt; [ ! a = b ] && echo not',
    "test numbers": "for o in eq ne lt le gt ge; do [ 2 -$o 3 ] && echo $o; done",
    "test and or": '[ 1 = 1 -a 2 = 2 ] && echo a; [ 1 = 2 -o 2 = 2 ] && echo o; [ \\( 1 = 1 \\) ] && echo p',
    "for args": 'set -- x "y z"; for a; do echo "<$a>"; done; for a in "$@"; do echo "[$a]"; done',
    "for empty": "for a in; do echo no; done; echo done",
    "for glob": "touch p.c q.c; for f in *.c; do echo ${f%.c}.o; done",
    "nested loops": "for a in 1 2; do for b in 1 2 3; do [ $b = 2 ] && continue 2; echo $a$b; done; done",
    "break n": "while true; do while true; do break 2; done; echo no; done; echo out",
    "loop redirect": "for i in 1 2 3; do echo $i; done > f; while read l; do echo \"<$l>\"; done < f",
    "case patterns": "for x in a.c b.h ab '' '*'; do case \"$x\" in *.c|*.h) echo src;; a?) echo two;; '') echo empty;; '*') echo star;; esac; done",
    "case classes": "for x in A z 5 _; do case $x in [[:upper:]]) echo up;; [[:lower:]]) echo low;; [!a-z0-9]) echo punct;; *) echo dig;; esac; done",
    "function scope": "x=g; f() { local x=l; g; echo $x; }; g() { echo $x; x=changed; }; f; echo $x",
    "function redirect": "f() { echo out; echo err >&2; }; f 2>&1 >/dev/null; f > a 2> b; cat a b",
    "function override": "f() { echo 1; }; f; f() { echo 2; }; f; unset -f f; f 2>/dev/null; echo $?",
    "function args": 'f() { echo $# "$1" "$3"; shift 2; echo "$@"; }; f a b "c d" e',
    "many positionals": "set -- 1 2 3 4 5 6 7 8 9 ten eleven; echo $9 ${10} ${11}; shift 9; echo $1 $#",
    "star vs at": 'IFS=,; set -- a b c; echo "$*"; echo "$@"',
    "pipe status": "true | false; echo $?; false | true; echo $?; echo a | (read x; echo got $x)",
    "long pipe": "echo hello | cat | cat | cat | cat | tr a-z A-Z | rev",
    "fd dup": "{ echo o; echo e >&2; } 2>&1 | sort; echo x 1>&2 2>/dev/null; exec 3> f; echo three >&3; exec 3>&-; cat f",
    "redirect both": "{ echo o; echo e >&2; } &> f; sort f; echo hi | tee g > /dev/null; cat g",
    "here string": 'cat <<< "a $((1+1))"; read a b <<< "x y"; echo $b$a',
    "heredoc tabs": "cat <<-E\n\tindented $((1+1))\n\t\tmore `echo x`\n\tE\necho after",
    "heredoc in loop": "for i in 1 2; do cat <<E\nline $i\nE\ndone",
    "substitution trailing": 'x=$(printf "a\\n\\n\\n"); echo "[$x]"; echo $(echo a   b); echo "$(echo a   b)"',
    "substitution status": "x=$(false); echo $?; x=$(exit 5); echo $?",
    "read options": r"echo 'a\b c' | { read -r x; echo $x; }; echo a:b:c | { IFS=: read x y; echo $y; }",
    "read eof": "read x < /dev/null; echo $?; printf 'no newline' | { read x; echo $? $x; }",
    "subshell exit": "(exit 4); echo $?; (cd /; pwd); [ $(pwd) = / ] || echo stayed",
    "cd": "mkdir -p d/e; cd d/e; cd ..; basename $PWD; cd - > /dev/null; basename $PWD; cd nowhere 2>/dev/null; echo $?",
    "and or chain": "false && echo a || echo b; true || echo c && echo d; false || false; echo $?",
    "set e": "set -e; echo a; false; echo b",
    "set e guarded": "set -e; false || true; if false; then :; fi; echo ok; (false); echo no",
    "set u": "set -u; echo ${x-ok}; echo $x; echo no",
    "set x": "set -x; echo traced; x=1; set +x; echo off",
    "set f": "touch zz1; set -f; echo zz*; set +f; echo zz*",
    "special vars": '[ $$ -gt 1 ] && echo pid; echo $0 | grep -c .; echo ${PPID:+ppid}',
    "glob hidden": "touch .h v; echo *; echo .h*; mkdir s; touch s/1 s/2; echo s/*; echo */1",
    "glob quoted": "touch x1; echo 'x*' \"x\"* x\\*",
    "split ifs": 'IFS=" :"; v="a: b::c"; for w in $v; do echo "[$w]"; done',
    "split none": 'v="a b"; IFS=; for w in $v; do echo "[$w]"; done',
    "tilde": 'HOME=/h; echo ~ ~/x "~"',
    "comments": "echo a # comment\n# whole line\necho b#c",
    "line continuation": "echo a \\\n b; x=1 && \\\necho $x",
    "semicolons": "echo a;echo b; if true;then echo c;fi",
    "exit trap": "trap 'echo bye' EXIT; echo hi",
    "signal trap": "trap 'echo caught' USR1; kill -USR1 $$; echo after",
    "exit status": "f() { return 300; }; f; echo $?; exit 256",
    "unterminated": "echo 'abc",
    "bad for": "for in; do; done",
    "bad paren": "echo a; ( echo b",
    "not executable": "echo x > nx; ./nx 2>/dev/null; echo $?; /nonexistent/x 2>/dev/null; echo $?",
    "command builtin": "command -v echo; type cd; command echo hi",
    "colon": ": ${x:=val}; echo $x; :; echo $?",
    "eval quoting": "x='a b'; eval \"y='$x'\"; echo \"$y\"; eval 'echo $((1+1))'; eval false; echo $?",
    "source args": ". ./lib.sh; libfn arg; . ./nolib 2>/dev/null; echo $?",
    "exec": "(exec echo replaced; echo no); echo outer",
    "wait status": "(exit 3) & wait $!; echo $?; sleep 0.05 & p=$!; wait $p; echo $?",
    "background order": "{ sleep 0.1; echo late; } & echo early; wait",
    "env passing": "export A=1; sh -c 'echo $A'; env -i B=2 sh -c 'echo $B$A'",
    "while read vars": "printf '1 a\\n2 b\\n' > f; while read n l; do s=$((s+n)); done < f; echo $s",
    "big loop": "i=0; s=0; while [ $i -lt 2000 ]; do s=$((s+i)); i=$((i+1)); done; echo $s",
    "long string": "x=ab; for i in 1 2 3 4 5 6 7 8 9 10; do x=$x$x; done; echo ${#x}",
    "deep recursion": "f() { [ $1 = 0 ] && { echo end; return; }; f $(($1-1)); }; f 200",
    "unicode": "echo 'h\u00e9llo'; x='\u4e16'; echo $x",
    "function in pipe": "up() { tr a-z A-Z; }; echo abc | up; echo $(echo x | up)",
    "umask redirect error": "echo x > /nonexistent/f; echo $?",
    "arith vars": "a=b; b=4; echo $((a+1)); n=08; echo $((10#$n+1))",
    "let": "let x=2+3; echo $x; let 0; echo $?",
    "brace groups": "{ echo a; false; }; echo $?; { echo b; } | cat",
    "until break": "n=0; until false; do n=$((n+1)); [ $n = 3 ] && break; done; echo $n",
    "pwd": "cd /usr/../usr; pwd; cd /; pwd",
}


class Script:
    """Writes a random script that uses the listed features."""

    def __init__(self, rng):
        self.rng = rng
        self.names = ["a", "b", "c", "v"]
        self.loops = 0

    def pick(self, *options):
        return self.rng.choice(options)

    def name(self):
        return self.rng.choice(self.names)

    def literal(self):
        return self.pick("x", "foo", "a.b.c", "two words", "", "/usr/lib/x.so", "*", "-n", "A B  C", "1:2:3", "~", str(self.rng.randrange(-50, 500)))

    def number(self, depth=0):
        if depth > 2 or self.rng.random() < 0.3:
            return self.pick(str(self.rng.randrange(100)), "n", "$n", "m", "0x1f", "010")
        left, right = self.number(depth + 1), self.number(depth + 1)
        return self.pick(f"{left}{self.pick('+', '-', '*', '<', '>=', '==', '!=', '&&', '||', '&', '|', '^', '<<1+')}{right}",
                         f"({left} + {right})", f"{left} ? {right} : 3", f"-{left.lstrip('-')}", f"!{left}", f"{left} / 7", f"{left} % 5", "n++", "m -= 2", f"n = {left}")

    def word(self, depth=0):
        """Something that expands to text, quoted or not."""
        v = self.name()
        text = self.pick(
            f"${v}", f"${{{v}}}", f"${{{v}:-{self.pick('def', 'd e', '$n')}}}", f"${{{v}-none}}", f"${{{v}:+set}}", f"${{#{v}}}",
            f"${{{v}#{self.pick('?', '*.', 'f', '[a-m]', '* ')}}}", f"${{{v}##{self.pick('*.', '*/', '*:')}}}",
            f"${{{v}%{self.pick('.*', '?', '/*', ' *')}}}", f"${{{v}%%{self.pick('.*', ':*')}}}",
            "$?", "$#", "$1", "$n", "$((" + self.number() + "))", "lit", "'single $a'",
            f"$({self.simple(depth + 1)})" if depth < 2 else "$m", f"`echo ${v}`" if depth == 0 else "q")
        if text.startswith("'") or self.rng.random() < 0.35:
            return text
        return f'"{self.pick("", "<", "p ")}{text}{self.pick("", ">", " $b")}"'

    def simple(self, depth=0):
        """One simple command."""
        w = lambda: self.word(depth)
        return self.pick(
            lambda: f"echo {w()} {w()}", lambda: f"echo {w()}", lambda: f"echo {w()} {w()} {w()}",
            lambda: f"printf '{self.pick('[%s]', '%s,', '%5s|', '%-6s|', '%.2s;')}' {w()} {w()}; echo",
            lambda: f"printf '{self.pick('%d', '%03d', '%x', '%o', '%+d')}\\n' {self.rng.randrange(-99, 999)}",
            lambda: f"{self.name()}={w()}", lambda: f"{self.name()}='{self.literal()}'", lambda: f"n=$(({self.number()}))", lambda: f"((n = {self.number()}))",
            lambda: f"let 'm = {self.number()}'", lambda: f"set -- {w()} {w()}; echo $# \"$*\"", lambda: "shift; echo $#", lambda: f"unset {self.name()}",
            lambda: f"echo {w()} | tr a-m A-M", lambda: f"echo {w()} {w()} | {{ read x y; echo \"$y/$x\"; }}", lambda: f"cat <<E\n{self.name()}=${self.name()} $((n+1))\nE",
            lambda: f"cat <<'E'\nraw $a\nE", lambda: f"cat <<< {w()}", lambda: f"echo {w()} > out; cat out", lambda: f"echo {w()} >> log; cat < log",
            lambda: f"touch {self.pick('f1 f2', 'g.c h.c', '.hid')}; echo {self.pick('f*', '*.c', '[a-h]*', '?1', '*')}", lambda: f"eval 'echo {w().replace(chr(39), '')}'",
            lambda: f"export {self.name()}; sh -c 'echo ${self.name()}'", lambda: f"IFS=: read x y z <<< {w()}; echo \"$x,$y\"", lambda: f"echo {w()} 2>&1 >/dev/null; echo $?",
            lambda: f"nosuch_cmd {w()} 2>/dev/null; echo $?", lambda: f"IFS={self.pick(':', '.', chr(39) + ' ' + chr(39))}", lambda: "true", lambda: "false",
        )()

    def test(self):
        w = self.word
        return self.pick(f"[ {w()} = {w()} ]", f"[ -n \"${self.name()}\" ]", f"test -z \"${self.name()}\"", f"[ $n -{self.pick('lt', 'ge', 'eq')} {self.rng.randrange(99)} ]",
                         f"(( {self.number()} ))", "true", "false", "! false", f"[ -f {self.pick('lib.sh', 'none')} ]", f"echo {w()} | grep -q {self.pick('a', 'o', '1')}")

    def statement(self, depth=0):
        if depth >= 3 or self.rng.random() < 0.45:
            return self.simple()
        body = lambda: self.block(depth + 1)
        self.loops += 1
        i = f"i{self.loops}"
        jump = self.pick("", "", f"[ ${i} = 2 ] && {self.pick('break', 'continue')}; ")
        return self.pick(
            lambda: f"if {self.test()}; then {body()}; elif {self.test()}; then {body()}; else {body()}; fi",
            lambda: f"if {self.test()}; then {body()}; fi",
            lambda: f"for {i} in 1 {self.word()} 2 {self.word()}; do {jump}echo \"{i}=${i}\"; {body()}; done",
            lambda: f"for (({i}=0; {i}<{self.rng.randrange(4)}; {i}++)); do {jump}{body()}; done",
            lambda: f"{i}=0; {self.pick(f'while [ ${i} -lt 3 ]', f'until [ ${i} = 3 ]')}; do {i}=$(({i}+1)); {jump}{body()}; done",
            lambda: f"case {self.word()} in {self.pick('a*', '[0-9]*', chr(39) + '*' + chr(39))}) {body()};; {self.pick('*.c|f*', '??', chr(34) + chr(34))}) {body()};; *) {body()};; esac",
            lambda: f"( {body()}; echo in $n ); echo out $n $?",
            lambda: f"{{ {body()}; }} {self.pick('> out; cat out', '| cat', '2>&1', '| sort')}",
            lambda: f"fn{i}() {{ local {self.name()}=loc; {body()}; return {self.rng.randrange(5)}; }}; fn{i} {self.word()} {self.word()}; echo r$?",
            lambda: f"{self.test()} {self.pick('&&', '||')} {{ {body()}; }}", lambda: f"{{ {body()}; }} & wait $!; echo $?",
            lambda: f"trap 'echo trapped $n' {self.pick('EXIT', 'USR1')}; kill -USR1 $$ 2>/dev/null; {body()}" if depth == 0 else self.simple(),
            lambda: f"( exit {self.rng.randrange(9)} ) || echo failed $?",
        )()

    def block(self, depth):
        # A here-document has to be followed by a new line, so always use those.
        return "\n".join([""] + [self.statement(depth) for _ in range(self.rng.randrange(1, 3))] + [":"])

    def script(self):
        lines = [f"{v}='{self.literal()}'" for v in self.names] + [f"n={self.rng.randrange(9)} m=3"]
        if self.rng.random() < 0.3:
            lines.append("set -" + self.pick("e", "u", "f", "x"))
        lines += [self.statement() for _ in range(self.rng.randrange(2, 7))]
        text = "\n".join(lines)
        if self.rng.random() < 0.06:  # a syntax error, somewhere
            at = self.rng.randrange(len(text))
            text = text[:at] + self.pick(")", "'", ";;", "fi", "}", "done") + text[at:]
        return text


def cases(kind):
    if kind == "check":
        for name, script in FIXED.items():
            yield name, ("-c", script)
            yield name + ", from a file", ("file", script)
    rng = random.Random({"check": 21, "held": 26027411}[kind])
    for i in range(250):
        yield f"random {i}", (rng.choice(["-c", "file"]), Script(rng).script())


def write(path, case):
    os.makedirs(os.path.join(path, "start"))
    for name, text in {"how": case[0], "script.sh": case[1] + "\n", "start/lib.sh": "fromlib=yes\nlibfn() { echo lib $1; }\n"}.items():
        with open(os.path.join(path, name), "w") as f:
            f.write(text)


def command(program, path):
    script = os.path.join(path, "script.sh")
    with open(os.path.join(path, "how")) as f, open(script) as g:
        return [program, "-c", g.read()] if f.read() == "-c" else [program, "../script.sh"], os.path.join(path, "start")
