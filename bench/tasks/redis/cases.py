"""
Cases for the redis task: conversations with a `redis-server` that listens on a Unix socket.

Each case is a short Python script, `talk.py`, which uses the functions in drive() below. command() starts
a new server and this file, which runs the script, prints every reply as Python writes it, and stops the server.
To look at one case by hand, in a copy of its directory:

    python3 TOOLS/cases.py /path/to/redis-server
"""

import _socket
import os
import sys
import time

PROGRAM = "redis-server"
BUILD = ["make", "-j4", "redis-server"]
MESSAGES = "exact"
COPY = True

SOCKET = "redis.sock"
ARGUMENTS = ["--port", "0", "--unixsocket", SOCKET, "--save", ""]
PATIENCE = 1.0  # seconds without any progress until the server counts as hanging


class Failure(Exception):
    pass


def encode(*words):
    """A command as an array of bulk strings, which is what clients normally send."""
    words = [w if isinstance(w, bytes) else str(w).encode() for w in words]
    return b"*%d\r\n" % len(words) + b"".join(b"$%d\r\n%s\r\n" % (len(w), w) for w in words)


def show(data):
    """Bytes as Python writes them. Long ones are cut, but with a checksum of everything."""
    if len(data) <= 300:
        return repr(data)[1:]
    from zlib import crc32
    return f"{data[:40]!r}...{data[-20:]!r} ({len(data)} bytes, checksum {crc32(data):08x})"


def start(program):
    """Start a server and return its process id."""
    return os.posix_spawn(program, [program, *ARGUMENTS], {"PATH": "/usr/bin:/bin", "LC_ALL": "C"}, file_actions=[
        (os.POSIX_SPAWN_OPEN, fd, os.devnull, os.O_RDWR, 0) for fd in (0, 1, 2)])


def drive(program, server):
    """Run ./talk.py with a server, which is a child of this process, and then stop the server."""
    out = []
    status = None  # of the server, once it has stopped

    def check_server():
        nonlocal status
        if status is None:
            pid, found = os.waitpid(server, os.WNOHANG)
            if pid:
                status = os.waitstatus_to_exitcode(found)
        if status is not None:
            raise Failure(f"the server stopped by itself, with status {status}")

    def open_socket():
        """Connect, waiting for a server that is still starting."""
        give_up = time.monotonic() + 2 * PATIENCE
        while True:
            s = _socket.socket(_socket.AF_UNIX, _socket.SOCK_STREAM)
            try:
                s.connect(SOCKET)
                s.settimeout(PATIENCE)
                return s
            except OSError:
                s.close()
            check_server()
            if time.monotonic() > give_up:
                raise Failure("can't connect to the server")
            time.sleep(0.0005)

    def settle():
        """Wait until the server has dealt with everything sent so far, by asking it something else, a few times."""
        for _ in range(3):
            helper.sendall(encode("GET", "no such key"))
            found = b""
            while len(found) < 5:
                found += helper.recv(5 - len(found)) or fail("the server closed another connection")
            if found != b"$-1\r\n":
                fail(f"another connection got {found!r}")

    def fail(message):
        raise Failure(message)

    class Client:
        count = 0

        def __init__(self):
            Client.count += 1
            self.name = f"client {Client.count}"
            self.socket = open_socket()
            self.data = b""
            self.closed = False

        def print(self, text):
            out.append(f"{self.name}: {text}\n")

        def more(self):
            """Receive more. Returns whether there was any."""
            try:
                new = self.socket.recv(1 << 20)
            except ConnectionResetError:
                new = b""
            self.data += new
            self.closed = not new
            return not self.closed

        def line_end(self, start):
            while True:
                end = self.data.find(b"\r\n", start)
                if end >= 0:
                    return end + 2
                if not self.more():
                    return None

        def reply(self):
            """Receive one reply. Returns None if the connection closes first."""
            end = self.line_end(0)
            if end is None:
                return None
            if self.data[:1] == b"$" and self.data[1:end - 2].isdigit():
                end += int(self.data[1:end - 2]) + 2
                parts, size = [self.data], len(self.data)
                while size < end:  # without joining each time, as it can be long
                    self.data = b""
                    if not self.more():
                        self.data = b"".join(parts)
                        return None
                    parts.append(self.data)
                    size += len(self.data)
                self.data = b"".join(parts)
            found, self.data = self.data[:end], self.data[end:]
            return found

        def send(self, data):
            """Send bytes as they are."""
            try:
                self.socket.sendall(data)
            except (BrokenPipeError, ConnectionResetError):
                pass  # it may close the connection before it has read everything

        def read(self, count=1, label=""):
            """Print the next replies."""
            for _ in range(count):
                found = self.reply()
                if found is None:
                    self.print(f"{label}closed after {show(self.data)}")
                    return
                self.print(label + show(found))

        def call(self, *words):
            """Send a command and print the reply."""
            self.send(encode(*words))
            self.read(1, " ".join(show(w if isinstance(w, bytes) else str(w).encode()) for w in words) + " -> ")

        def pipeline(self, commands):
            """Send several commands at once, and print the replies."""
            self.send(b"".join(encode(*words) for words in commands))
            self.read(len(commands))

        def pieces(self, data, sizes):
            """Send bytes in pieces of these sizes, over and over, each only after the server has seen the one before."""
            at = n = 0
            while at < len(data):
                self.send(data[at:at + sizes[n % len(sizes)]])
                at += sizes[n % len(sizes)]
                n += 1
                settle()

        def rest(self):
            """Print everything the server has sent, and whether it closed the connection."""
            settle()
            self.socket.setblocking(False)
            try:
                while self.more():
                    pass
            except BlockingIOError:
                pass
            self.socket.settimeout(PATIENCE)
            self.print(f"has {show(self.data)}" + (", and is closed" if self.closed else ""))
            self.data = b""

        def finish(self):
            """Say that nothing more will be sent, and then do until_closed()."""
            self.socket.shutdown(_socket.SHUT_WR)
            self.until_closed()

        def until_closed(self):
            """Print everything that comes until the server closes the connection."""
            while self.more():
                pass
            self.print(f"closed after {show(self.data)}")

        def close(self):
            self.socket.close()

    def restart():
        """Kill the server, which leaves its socket behind, and start another."""
        nonlocal server, helper
        os.kill(server, 9)
        os.waitpid(server, 0)
        server = start(program)
        helper = open_socket()

    def terminate():
        """Ask the server to stop, and print its exit status."""
        nonlocal status
        os.kill(server, 15)
        give_up = time.monotonic() + PATIENCE
        while time.monotonic() < give_up:
            pid, found = os.waitpid(server, os.WNOHANG)
            if pid:
                status = os.waitstatus_to_exitcode(found)
                out.append(f"stopped with status {status}, {'leaving' if os.path.exists(SOCKET) else 'removing'} the socket\n")
                return
            time.sleep(0.001)
        fail("the server didn't stop")

    try:
        with open("talk.py") as f:
            script = f.read()
        helper = open_socket()
        exec(script, {"connect": Client, "encode": encode, "settle": settle, "sleep": time.sleep, "restart": restart,
                      "terminate": terminate})
        if status is None:
            settle()
            check_server()
        return 0
    except (Failure, OSError) as e:
        if isinstance(e, TimeoutError):
            e = "no answer from the server"
        if status is None:
            try:
                time.sleep(0.02)  # a server that crashes closes its connections a little before it ends
                check_server()
            except Failure as died:
                e = died
        out.append(f"FAILED: {e}\n")
        return 1
    finally:
        if status is None:
            os.kill(server, 9)
            os.waitpid(server, 0)
        sys.stdout.write("".join(out))
        sys.stdout.flush()


FIXED = {
    "set, get, del": """
a = connect()
a.call("SET", "key", "value")
a.call("GET", "key")
a.call("GET", "other")
a.call("SET", "key", "new value")
a.call("GET", "key")
a.call("DEL", "key")
a.call("GET", "key")
a.call("DEL", "key")
""",
    "command names in any case": """
a = connect()
a.call("set", "k", "1")
a.call("SeT", "K", "2")
a.call("get", "k")
a.call("gEt", "K")
a.call("del", "K")
a.call("Del", "k", "K")
""",
    "del several": """
a = connect()
for i in range(10):
    a.call("SET", i, "v")
a.call("DEL", 1, 2, 3)
a.call("DEL", 2, 3, 4, "none", 5)
a.call("DEL", 6, 6, 6, 7)
a.call("DEL", *range(10))
a.call("DEL", *range(10))
""",
    "empty strings": """
a = connect()
a.call("SET", "", "empty key")
a.call("SET", "k", "")
a.call("GET", "")
a.call("GET", "k")
a.call("DEL", "", "k")
a.call("GET", "")
""",
    "binary": """
a = connect()
everything = bytes(range(256))
a.call("SET", everything, everything[::-1])
a.call("GET", everything)
a.call("SET", b"a\\0b", b"\\0")
a.call("SET", b"a\\0c", b"\\r\\n$5\\r\\n")
a.call("SET", "a", "just a")
a.call("GET", b"a\\0b")
a.call("GET", b"a\\0c")
a.call("GET", b"a")
a.call("GET", b"a\\0")
a.call("DEL", b"a\\0", b"a\\0b", everything)
a.call("GET", b"a\\0b")
a.call("GET", b"a\\0c")
""",
    "keys that differ after a zero byte": """
a = connect()
a.pipeline([("SET", b"same\\0%03d" % i, i) for i in range(500)])
a.pipeline([("GET", b"same\\0%03d" % i) for i in range(510)])
a.pipeline([("DEL", b"same\\0%03d" % i) for i in range(0, 500, 3)])
a.pipeline([("GET", b"same\\0%03d" % i) for i in range(500)])
""",
    "values like numbers": """
a = connect()
for v in ("0", "1", "-1", "9999", "10000", "10001", "007", "+5", "-0", " 1", "1 ", "1.0", "1e3", "0x10", "--1", "-",
          "2147483647", "2147483648", "-2147483649", "9223372036854775807", "9223372036854775808",
          "-9223372036854775808", "-9223372036854775809", "18446744073709551615", "123456789012345678901234567890"):
    a.call("SET", v, v)
    a.call("GET", v)
a.call("SET", "1", "1", "GET")
a.call("SET", "0", "text", "GET")
a.call("DEL", 0, 1, "-1", "007", "7")
""",
    "value lengths": """
a = connect()
for size in (1, 19, 20, 21, 31, 32, 43, 44, 45, 63, 64, 65, 100, 191, 192, 255, 256, 257, 1023, 1024, 1025, 4096):
    a.call("SET", size, "x" * (size - 1) + "y")
for size in (1, 19, 20, 21, 31, 32, 43, 44, 45, 63, 64, 65, 100, 191, 192, 255, 256, 257, 1023, 1024, 1025, 4096):
    a.call("GET", size)
""",
    "key lengths": """
a = connect()
sizes = (1, 22, 23, 31, 32, 33, 63, 64, 127, 128, 129, 255, 256, 257, 1000, 20000, 70000, 300000)
for size in sizes:
    a.call("SET", "k" * size, size)
for size in sizes:
    a.call("GET", "k" * size)
    a.call("GET", "k" * (size + 2000))
a.call("DEL", *["k" * size for size in sizes])
""",
    "long values": """
a = connect()
sizes = (16000, 16384, 16385, 32766, 32767, 32768, 32769, 65535, 65536, 65537, 100000, 1000000)
for size in sizes:
    a.call("SET", size, (b"%d," % size * size)[:size])
for size in sizes:
    a.call("GET", size)
a.call("SET", 65536, "short", "GET")
a.call("SET", 32768, "x" * 50000, "GET")
a.call("GET", 32768)
a.call("DEL", *sizes)
""",
    "very long value": """
a = connect()
a.call("SET", "k", b"0123456789abcdef" * 600000)
a.call("GET", "k")
a.call("SET", "k", b"fedcba9876543210" * 300000, "GET")
a.call("GET", "k")
a.call("DEL", "k")
a.call("GET", "k")
""",
    "nx and xx": """
a = connect()
a.call("SET", "k", "1", "XX")
a.call("GET", "k")
a.call("SET", "k", "2", "NX")
a.call("GET", "k")
a.call("SET", "k", "3", "NX")
a.call("GET", "k")
a.call("SET", "k", "4", "XX")
a.call("GET", "k")
a.call("SET", "k", "5", "xX", "xx")
a.call("SET", "k", "6", "Nx", "nx", "nX")
a.call("GET", "k")
a.call("DEL", "k")
a.call("SET", "k", "7", "XX")
a.call("SET", "k", "8", "nx")
a.call("GET", "k")
""",
    "set with get": """
a = connect()
a.call("SET", "k", "1", "GET")
a.call("SET", "k", "2", "GET")
a.call("GET", "k")
a.call("SET", "k", "3", "NX", "GET")
a.call("GET", "k")
a.call("SET", "k", "4", "get", "xx")
a.call("GET", "k")
a.call("SET", "k", "5", "Get", "GET", "gEt")
a.call("GET", "k")
a.call("SET", "new", "6", "XX", "GET")
a.call("GET", "new")
a.call("SET", "new", "7", "GET", "NX", "GET")
a.call("GET", "new")
a.call("SET", "new", b"", "GET")
a.call("SET", "new", "x" * 5000, "GET")
a.call("SET", "new", "8", "GET")
""",
    "options that don't exist": """
a = connect()
a.call("SET", "k", "old")
a.call("SET", "k", "1", "NX", "XX")
a.call("SET", "k", "2", "XX", "NX")
a.call("SET", "k", "3", "NO")
a.call("SET", "k", "4", "")
a.call("SET", "k", "5", "N")
a.call("SET", "k", "6", "NXX")
a.call("SET", "k", "7", "XXX")
a.call("SET", "k", "8", "GETS")
a.call("SET", "k", "9", "GE")
a.call("SET", "k", "10", "XX", "k")
a.call("SET", "k", "11", "12", "13", "14")
a.call("SET", "k", "16", "GET", "XX", "nonsense")
a.call("GET", "k")
""",
    "wrong number of arguments": """
a = connect()
a.call("GET")
a.call("GET", "a", "b")
a.call("gEt", "a", "b", "c")
a.call("SET")
a.call("SET", "a")
a.call("set", "a")
a.call("DEL")
a.call("del")
a.call("GET", "a")
""",
    "commands that don't exist": """
a = connect()
a.call("FOO")
a.call("foo", "bar")
a.call("GETT", "a", "b", "c")
a.call("SE", "", "b c", "'quoted'", 5)
a.call("")
a.call("", "x")
a.call("GET ", "k")
a.call("line\\r\\nbreak", "one\\r\\ntwo", "three\\nfour")
a.call(b"\\xff\\x00\\x01", b"\\x80\\x00z", b"\\t")
a.call("N" * 127, "x")
a.call("N" * 128, "x")
a.call("N" * 300, "y" * 300)
a.call("NONE", "y" * 127, "z")
a.call("NONE", "y" * 125, "z")
a.call("NONE", "y" * 124, "z")
a.call("NONE", "y" * 100, "z" * 20, "w")
a.call("NONE", "y" * 100, "z" * 50, "w")
a.call("NONE", *["arg%d" % i for i in range(60)])
a.call("SET", "still", "works")
a.call("GET", "still")
""",
    "pipeline": """
a = connect()
a.pipeline([("SET", "a", 1), ("GET", "a"), ("SET", "a", 2, "GET"), ("DEL", "a"), ("GET", "a"), ("FOO", "x"), ("GET",), ("DEL", "a")])
a.pipeline([("SET", i % 7, i) for i in range(100)] + [("GET", i) for i in range(9)])
a.pipeline([("GET", 3)] * 300)
""",
    "long pipeline": """
a = connect()
a.pipeline([("SET", "key:%d" % i, "value %d" % (i * 7919 % 1009)) for i in range(2000)])
a.pipeline([("GET", "key:%d" % i) for i in range(2050)])
a.pipeline([("DEL", "key:%d" % i, "key:%d" % (i + 1)) for i in range(0, 2050, 3)])
a.pipeline([("GET", "key:%d" % i) for i in range(2050)])
""",
    "one byte at a time": """
a = connect()
a.pieces(encode("SET", "key", "value") + encode("GET", "key") + encode("DEL", "key", "b") + b"GET key\\r\\n", [1])
a.read(4)
""",
    "pieces": """
a = connect()
data = b"".join(encode("SET", i, "v" * i) + encode("GET", i) for i in range(40))
a.pieces(data, [3, 7, 100, 1, 1, 50])
a.read(80)
""",
    "a command in pieces has no answer yet": """
a = connect()
data = encode("SET", "k", "value")
for part in (b"*3", b"\\r", b"\\n$3\\r\\nSE", b"T\\r\\n", b"$1\\r\\nk\\r\\n$", b"5\\r", b"\\nvalue", b"\\r"):
    a.send(part)
    a.rest()
a.send(b"\\n")
a.rest()
a.call("GET", "k")
""",
    "long value in pieces": """
a = connect()
value = b"".join(b"%d " % i for i in range(30000))
a.pieces(encode("SET", "k", value), [40000, 9, 1, 20000, 65536])
a.read()
a.call("GET", "k")
a.pieces(encode("SET", "j", value[:40000])[:-1], [35, 32768, 5000])
a.rest()
a.pieces(b"\\n" + encode("GET", "j") + encode("SET", "k", value[:33000], "GET") + encode("GET", "k"), [50000])
a.read(4)
""",
    "long values in a pipeline": """
a = connect()
a.pipeline([("SET", i, bytes([65 + i]) * (30000 + 1000 * i)) for i in range(8)] + [("GET", i) for i in range(8)])
a.pipeline([("SET", "k", "x" * 40000), ("SET", "k", "y" * 32768, "GET"), ("GET", "k"), ("DEL", "k"), ("GET", "k")] * 3)
""",
    "nothing to do": """
a = connect()
a.send(b"\\r\\n\\n*0\\r\\n*-1\\r\\n*-5\\r\\n\\r\\n   \\r\\n")
a.rest()
a.send(b"*0\\r\\n" + encode("SET", "a", "b") + b"\\r\\n" + encode("GET", "a") + b"*-1\\r\\n")
a.read(2)
a.rest()
""",
    "inline commands": """
a = connect()
a.send(b"SET key value\\r\\n")
a.read()
a.send(b"get key\\n")
a.read()
a.send(b"  SET   key\\tnew    \\r\\nGET key\\r\\nDEL key none\\r\\nGET key\\n")
a.read(4)
a.send(b"FOO bar\\r\\nGET\\r\\nSET a b nx xx\\r\\nSET a b get\\r\\nGET a\\r\\n")
a.read(5)
a.call("GET", "a")
""",
    "inline quotes": r'''
a = connect()
for line in (rb'"SET" "a b" "c d"', rb"GET 'a b'", rb'SET k "x\n\r\t\a\b\\\"\x41\x00\xfF\xg1\q"',
             rb"SET k 'it\'s \n \x41 \\ '", b"SET k '\"'", b'SET "" ""', b"GET ''",
             b"SET k a\"b", b"SET k a'b'", b'SET k ab"c d"', b"GET k", b'"get" k', b'SET k "\'" NX'):
    b = connect()
    b.send(line + b"\r\n")
    b.read()
    b.rest()
    a.call("GET", "k")
''',
    "inline with other bytes": """
a = connect()
a.send(b"SET k \\xff\\xfe\\x80\\x01\\r\\nGET k\\r\\n")
a.read(2)
a.send(b"SET k 1\\r2\\r\\n")
a.read()
a.call("GET", "k")
a.send(b"SET k 12345\\vx\\fy\\r\\n")
a.read()
a.call("GET", "k")
""",
    "unbalanced quotes": r'''
for line in (b'GET "k', b"GET 'k", b'GET "k"x', b"GET 'k'x", b'GET "k\\"', b"GET 'k\\'", b'"', b"GET k \""):
    a = connect()
    a.send(b"SET k v\r\n" + line + b"\r\nGET k\r\n")
    a.rest()
''',
    "inline in pieces": """
a = connect()
a.pieces(b"SET k 'some words'\\r\\nGET k\\r\\nDEL k\\nGET k\\r\\n", [5, 2, 1])
a.read(4)
a.send(b"GET k")
a.rest()
a.send(b"ey\\r")
a.rest()
a.send(b"\\n")
a.rest()
""",
    "long inline commands": """
a = connect()
a.send(b"SET k " + b"v" * 30000 + b"\\r\\nGET k\\r\\n")
a.read(2)
a.send(b"DEL " + b" ".join(b"k%d" % i for i in range(5000)) + b" k\\r\\n")
a.read()
a.send(b"SET k " + b"w" * 60000 + b"\\r\\nGET k\\r\\n")
a.read(2)
""",
    "too long inline command": """
a = connect()
a.send(b"x" * 80000)
a.until_closed()
b = connect()
b.send(b"SET k " + b"v" * 90000 + b"\\r\\n")
b.until_closed()
b = connect()
b.call("GET", "k")
""",
    "wrong number of parts": """
for line in (b"*x", b"*", b"*1x", b"* 1", b"*01", b"*+1", b"*1 ", b"*2147483648", b"*99999999999999999999", b"*3.0", b"*-", b"**1", b"*-x"):
    a = connect()
    a.send(line + b"\\r\\n$3\\r\\nGET\\r\\n$1\\r\\nk\\r\\n")
    a.rest()
""",
    "wrong lengths of parts": """
for line in (b"$x", b"$", b"$-1", b"$-0", b"$3x", b"$ 3", b"$03", b"$+3", b"$536870913", b"$99999999999999999999", b"$3.0", b"$$3"):
    a = connect()
    a.send(b"*2\\r\\n" + line + b"\\r\\nGET\\r\\n$1\\r\\nk\\r\\n")
    a.rest()
    b = connect()
    b.send(b"*2\\r\\n$3\\r\\nGET\\r\\n" + line + b"\\r\\nkey\\r\\n")
    b.rest()
""",
    "no dollar sign": """
for char in (b"+", b":", b"*", b"3", b" ", b"\\n", b"\\xff", b"'", b"\\t", b"\\\\", b'"', b"\\x01"):
    a = connect()
    a.send(b"*2\\r\\n$3\\r\\nGET\\r\\n" + char + b"1\\r\\nk\\r\\n")
    a.rest()
""",
    "too long lines": """
for start in (b"*", b"*2\\r\\n$", b"*2\\r\\n$3\\r\\nGET\\r\\n$", b"*1\\r\\n+"):
    a = connect()
    a.send(start + b"1" * 80000)
    a.until_closed()
    a = connect()
    a.send(start + b"1" * 1000)
    a.rest()
""",
    "error after good commands": """
a = connect()
a.send(encode("SET", "k", "v") + encode("GET", "k") + b"*1\\r\\nGET\\r\\n" + encode("SET", "k", "never"))
a.rest()
b = connect()
b.call("GET", "k")
b.send(encode("SET", "k", "x" * 50000) + encode("GET", "k") * 20 + b"*z\\r\\n" + encode("DEL", "k"))
b.read(21)
b.until_closed()
c = connect()
c.call("GET", "k")
""",
    "line ends are not checked": """
a = connect()
a.send(b"*2\\r\\n$3\\r\\nGETxx$1\\r\\nkyy" + b"*3\\rx$3\\rxSET\\r\\n$1\\r\\nk\\r\\n$1\\r\\nvzz" + encode("GET", "k"))
a.rest()
""",
    "several clients": """
a, b, c = connect(), connect(), connect()
a.call("SET", "k", "from a")
b.call("GET", "k")
c.call("SET", "k", "from c", "GET")
a.call("GET", "k")
b.call("DEL", "k")
a.call("GET", "k")
a.close()
b.call("SET", "k", "b", "NX")
c.call("GET", "k")
d = connect()
d.call("GET", "k")
""",
    "commands in turns": """
a, b = connect(), connect()
one, two = encode("SET", "k", "first value"), encode("SET", "k", "second")
a.send(one[:20])
settle()
b.send(two[:10])
settle()
a.send(one[20:])
a.read()
a.call("GET", "k")
b.send(two[10:])
b.read()
a.call("GET", "k")
""",
    "many clients": """
clients = [connect() for _ in range(150)]
for i, c in enumerate(clients):
    c.send(encode("SET", i, "value of %d" % i))
for c in clients:
    c.read()
for i, c in enumerate(clients):
    c.call("GET", (i + 1) % 150)
for c in clients[::2]:
    c.close()
for i, c in enumerate(clients[1::2]):
    c.call("DEL", i, i + 1)
""",
    "one client after another": """
for i in range(150):
    a = connect()
    a.call("SET", "last", i, "GET")
    a.close()
""",
    "clients that leave early": """
for n in range(1, 30):
    a = connect()
    a.send(encode("SET", "k", "value")[:n])
    if n % 2:
        settle()
    a.close()
a = connect()
a.call("GET", "k")
a.send(encode("SET", "k", "x" * 100000)[:70000])
settle()
a.close()
b = connect()
b.call("GET", "k")
b.send(encode("SET", "k", "complete"))
b.close()
settle()
c = connect()
c.call("GET", "k")
""",
    "clients that leave without reading": """
a = connect()
a.call("SET", "k", b"abcde" * 200000)
for _ in range(3):
    b = connect()
    b.send(encode("GET", "k") * 5)
    settle()
    b.close()
a.call("SET", "k", "short")
a.call("GET", "k")
""",
    "a client that sends no more": """
a = connect()
a.send(encode("SET", "k", "v") + encode("GET", "k"))
a.finish()
b = connect()
b.send(encode("GET", "k") + encode("DEL", "k")[:9])
b.finish()
c = connect()
c.finish()
""",
    "a client that reads late": """
a, b = connect(), connect()
b.call("SET", "k", b"0123456789" * 20000)
a.send(encode("GET", "k") * 30 + encode("GET", "none") + encode("GET", "k") * 3 + encode("FOO"))
settle()
b.call("SET", "k", "new")
b.call("DEL", "k")
b.call("GET", "k")
a.read(35)
a.call("GET", "k")
""",
    "many short answers read late": """
a, b = connect(), connect()
b.call("SET", "k", "v" * 90)
for _ in range(8):
    a.send(encode("GET", "k") * 1000)
    settle()
b.call("DEL", "k")
for _ in range(8):
    a.read(1000)
a.call("GET", "k")
""",
    "many long answers read late": """
a, b, c = connect(), connect(), connect()
c.call("SET", "k", "0123456789abcdef" * 1100)
a.send(encode("GET", "k") * 800)
b.send(encode("GET", "k") * 800)
settle()
b.close()
c.call("SET", "k", "short")
settle()
a.read(800)
a.call("GET", "k")
""",
    "short and long answers read late": """
a, b = connect(), connect()
b.call("SET", "long", "0123456789abcdef" * 1100)
b.call("SET", "short", "abcdefghij" * 50)
for n in (3, 20, 70):
    for _ in range(2):
        a.send((encode("GET", "long") + encode("GET", "short") * n + encode("GET", "none")) * (600 // n))
        settle()
    b.call("DEL", "none")
    a.read((n + 2) * (600 // n) * 2)
""",
    "a value changes while it's being sent": """
a, b = connect(), connect()
for i in range(4):
    b.call("SET", "k", bytes([97 + i]) * 400000)
    a.send(encode("GET", "k") * 2)
    settle()
b.call("DEL", "k")
a.read(8)
""",
    "many keys": """
a = connect()
a.pipeline([("SET", "k%d" % i, i) for i in range(6000)])
a.pipeline([("DEL", *["k%d" % i for i in range(j, 6000, 20)]) for j in range(1, 20)])
a.pipeline([("GET", "k%d" % i) for i in range(0, 6000, 5)])
a.pipeline([("SET", "k%d" % i, "again", "GET") for i in range(0, 6000, 7)])
a.pipeline([("DEL", "k%d" % i) for i in range(0, 6000, 4)])
""",
    "a command with many parts": """
a = connect()
for size in (1023, 1024, 1025, 5000):
    a.pipeline([("SET", i, i) for i in range(0, size, 100)])
    a.call("DEL", *range(size))
a.call("GET", *range(2000))
a.call("SET", "k", "v", *["XX"] * 2000)
a.call("SET", "k", "v", *["NX"] * 2000)
""",
    "stop": """
terminate()
""",
    "stop with clients and keys": """
a, b = connect(), connect()
a.pipeline([("SET", i, "v" * i) for i in range(100)])
b.call("GET", 50)
a.send(b"*2\\r\\n$3")
settle()
terminate()
a.read()
b.read()
""",
    "a socket left by an earlier server": """
a = connect()
a.call("SET", "k", "old")
restart()
a.read()
a = connect()
a.call("GET", "k")
a.call("SET", "k", "v")
a.call("GET", "k")
terminate()
""",
}


# This one sleeps, so it isn't among the first, which makes a check that fails early quicker.
LEFT_ALONE = """
a, b = connect(), connect()
a.pipeline([("SET", i, "value %d" % i) for i in range(5000)])
a.send(encode("SET", "k", "x" * 50000)[:-9])
b.send(b"GET ")
settle()
sleep(1.1)
a.rest()
a.send(b"x" * 7 + b"\\r\\n")
b.send(b"k\\r\\n")
a.read()
b.read()
b.pipeline([("GET", i) for i in range(0, 5000, 3)])
b.pipeline([("DEL", i) for i in range(5000)])
connect().call("SET", "k", "still here", "GET")
"""


def value(rng):
    """A value or key: mostly short, of many kinds."""
    kind = rng.randrange(9)
    if kind == 0:
        return str(rng.randrange(-2**rng.randrange(1, 66), 2**rng.randrange(1, 66))).encode()
    if kind == 1:
        return rng.choice([b"", b"0", b"-0", b"00", b"+1", b" 1", b"1.5", b"nx", b"GET", b"nil", b"$-1", b"*1", b"\r\n", b"\0", b"a\0b"])
    if kind < 4:
        return bytes(rng.randrange(256) for _ in range(rng.randrange(1, rng.choice([5, 50, 300]))))
    length = rng.randrange(1, rng.choice([5, 20, 50, 50, 300, 2000]))
    return bytes(rng.choice(b"abcdefghijklmnopqrstuvwxyz 0123456789:-") for _ in range(length))


def words(rng, keys):
    """A random command, now and then a wrong one."""
    case = lambda word: "".join(rng.choice([c.lower(), c]) for c in word)
    kind = rng.random()
    if kind < 0.4:
        options = [case(rng.choice(["NX", "XX", "GET", "GET"])) for _ in range(rng.choice([0, 0, 0, 1, 1, 2, 3]))]
        return (case("SET"), rng.choice(keys), value(rng), *options)
    if kind < 0.7:
        return (case("GET"), rng.choice(keys))
    if kind < 0.88:
        return (case("DEL"), *[rng.choice(keys) for _ in range(rng.choice([1, 1, 1, 2, 3, 8]))])
    if kind < 0.92:
        options = rng.sample(["NX", "XX", "GET", "N", "XXX", "GOT", "", "nothing"], rng.randrange(1, 4))
        return (case("SET"), rng.choice(keys), value(rng), *options)
    if kind < 0.96:
        return rng.choice([("GET",), ("SET",), ("SET", rng.choice(keys)), ("DEL",), ("GET", rng.choice(keys), rng.choice(keys))])
    name = "".join(rng.choice("abcXYZ_-.") for _ in range(rng.randrange(3, 12))) + "?"
    return (name, *[value(rng) for _ in range(rng.randrange(6))])


def random_calls(rng):
    """Several clients taking turns with the same few keys."""
    keys = [value(rng) for _ in range(rng.randrange(1, 12))]
    clients = rng.randrange(1, 5)
    script = f"c = [connect() for _ in range({clients})]\n"
    for _ in range(50):
        script += f"c[{rng.randrange(clients)}].call(*{words(rng, keys)!r})\n"
    return script


def random_pipeline(rng):
    """Batches of commands, sent at once or in pieces, some with long values."""
    keys = [value(rng) for _ in range(rng.randrange(1, 30))]
    script = "a, b = connect(), connect()\n"
    for _ in range(3):
        batch = [words(rng, keys) for _ in range(rng.choice([2, 15, 16, 17, 60]))]
        lines = ",\n    ".join(repr(w) for w in batch)
        if rng.randrange(3) == 0:
            size = rng.choice([9000, 16384, 32000, 40000, 150000])
            lines += f",\n    ('SET', {rng.choice(keys)!r}, {value(rng) + b'.'!r} * {size // 20}, 'GET'), ('GET', {rng.choice(keys)!r})"
        script += f"batch = [\n    {lines}]\n"
        if rng.randrange(2):
            script += "a.pipeline(batch)\n"
        else:
            sizes = [rng.choice([1, 2, 5, 30, 200, 1000, 5000]) for _ in range(rng.randrange(1, 6))] + [3000]
            script += f"a.pieces(b''.join(encode(*w) for w in batch), {sizes})\na.read(len(batch))\n"
        script += f"b.call('GET', {rng.choice(keys)!r})\n"
    return script


def random_keys(rng):
    """Many keys, which are added, replaced and deleted in another order."""
    count, prefix = rng.choice([20, 130, 600, 1500]), value(rng)[:40]
    script = f"a, n, p = connect(), {count}, {prefix!r}\n"
    for _ in range(4):
        step, start = rng.choice([1, 7, 11, 13, 17]), rng.randrange(100)
        keys = f"[p + b'%d' % (({start} + i * {step}) % n) for i in range({rng.choice(['n', 'n // 2', 'n // 3'])})]"
        command = rng.choice([f"('SET', k, {value(rng)!r} + k)", f"('SET', k, i, {rng.choice(['NX', 'XX', 'GET'])!r})",
                              "('GET', k)", "('DEL', k, k + b'0')"])
        script += f"a.pipeline([{command} for i, k in enumerate({keys})])\n"
    return script + "a.pipeline([('GET', p + b'%d' % i) for i in range(n)])\n"


def quoted(rng, word):
    """A word for an inline command, quoted if it has to be, or for no reason."""
    plain = word and all(33 <= c < 127 and c not in b"\"'\\" for c in word)
    if plain and rng.randrange(4):
        return word
    if b"\r" not in word and b"\n" not in word and b"\0" not in word and b"\\" not in word and rng.randrange(2):
        return b"'" + word.replace(b"'", b"\\'") + b"'"
    special = {10: b"\\n", 13: b"\\r", 9: b"\\t", 7: b"\\a", 8: b"\\b", 34: b'\\"', 92: b"\\\\"}
    return b'"' + b"".join(special.get(c) or (bytes([c]) if 32 <= c < 127 else b"\\x%02x" % c) for c in word) + b'"'


def random_inline(rng):
    """Inline commands, with a few quotes and bytes that don't belong there."""
    keys = [value(rng) for _ in range(rng.randrange(1, 6))]
    script = "a = connect()\n"
    for _ in range(25):
        parts = [w if isinstance(w, bytes) else w.encode() for w in words(rng, keys)]
        line = b"".join(quoted(rng, w) + b" " * rng.choice([1, 1, 1, 2]) for w in parts)
        if rng.randrange(4) == 0:
            at = rng.randrange(len(line))
            line = line[:at] + rng.choice([b'"', b"'", b"\\", b"\t", b"\xe9", b"\\x", b" "]) + line[at + rng.randrange(2):]
        line += rng.choice([b"\r\n", b"\r\n", b"\n"])
        script += f"a.send({line!r})\na.rest()\nif a.closed:\n    a = connect()\n"
    return script


def random_damage(rng):
    """Commands with a few wrong bytes."""
    keys = [value(rng) for _ in range(3)]
    script = "b = connect()\n"
    for _ in range(12):
        data = b"".join(encode(*words(rng, keys)) for _ in range(rng.randrange(1, 4)))
        for _ in range(rng.randrange(1, 3)):
            marks = [i for i, c in enumerate(data) if c in b"*$\r\n"]
            at = rng.choice([rng.randrange(len(data)), rng.choice(marks), rng.choice(marks) + 1])
            new = rng.choice([b"", b"", b"$", b"*", b"-", b"1", b"9", b"\r\n", b"\n", b" ", b"x", bytes([rng.randrange(256)])])
            data = data[:at] + new + data[at + rng.randrange(3):]
        script += f"a = connect()\na.send({data!r})\na.rest()\nb.call('GET', {rng.choice(keys)!r})\n"
    return script


def cases(kind):
    """Yield (name, script)."""
    import random  # here, as the cases themselves start quicker without it
    yield from FIXED.items()
    rng = random.Random({"check": 20270102}[kind])
    for make, count in ((random_calls, 50), (random_pipeline, 50), (random_keys, 20), (random_inline, 35), (random_damage, 45)):
        if make == random_keys:
            yield "left alone for a while", LEFT_ALONE
        for i in range(count):
            yield f"{make.__name__.replace('_', ' ')} {i}", make(rng)


def write(path, script):
    with open(os.path.join(path, "talk.py"), "w") as f:
        f.write(script.lstrip("\n"))


def command(program, path):
    # The shell starts the server, so that it starts while Python does, and then becomes Python, whose child the server is.
    # Python imports this file, as it then keeps it compiled, instead of running it. All this halves the time of a case.
    shell = ('program=$1 tools=$2 python=$3 code=$4; shift 4; "$program" "$@" >/dev/null 2>&1 & '
             'exec "$python" -I -S -c "$code" "$tools" "$program" $!')
    code = "import sys; sys.path.insert(0, sys.argv[1]); import cases; sys.exit(cases.drive(sys.argv[2], int(sys.argv[3])))"
    return ["sh", "-c", shell, "sh", program, os.path.dirname(os.path.abspath(__file__)), sys.executable, code, *ARGUMENTS], path


if __name__ == "__main__":
    program = os.path.abspath(sys.argv[1])
    sys.exit(drive(program, start(program)))
