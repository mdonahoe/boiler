#!/usr/bin/env python3
"""
Check that the features to keep still work: build the program, run it on every case in
cases/, and compare what it does with what the original did.

    feature_check.py            build in the current directory and run every case three times
    feature_check.py --clean    the same in a clean copy of the files that git tracks, as scoring does
    feature_check.py --stop     run each case once, stop at the first that fails, and print less (for scripts)

Each directory in cases/ has the input of one case, and expected/ has the original's
[exit status, output, messages]. tasks/NAME/cases.py describes a project:

    PROGRAM, BUILD      the program's path and the command that builds it
    MESSAGES            how to compare standard error: "exact", "any" (was there any) or "ignore"
    COPY                whether to run each case in a copy, as the program may change its files
    cases(kind)         yields (name, data). kind is "check", or "held" if there are hidden cases
    write(path, data)   puts the input in the empty directory path
    command(program, path)    returns (arguments, working directory[, file to use as input])
"""

import concurrent.futures
import json
import os
import re
import resource
import shutil
import signal
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
WORKERS = 4
REPEATS = 3  # a broken program may fail only sometimes, such as one that reads memory it never set
LARGEST_OUTPUT = 100_000_000
MEMORY = 4 << 30


def build(cases, directory):
    """Build in a directory. Returns what was printed if that fails."""
    result = subprocess.run(cases.BUILD, cwd=directory, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if result.returncode or not os.path.exists(os.path.join(directory, cases.PROGRAM)):
        return result.stdout.decode(errors="replace") or "the build made no " + cases.PROGRAM
    return None


def limit():
    """Stop a broken program from using up the machine. Programs started later inherit this."""
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))
    resource.setrlimit(resource.RLIMIT_FSIZE, (LARGEST_OUTPUT, LARGEST_OUTPUT))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def run(cases, program, path, timeout=10):
    """Run one case. Returns [exit status, output, messages]."""
    with tempfile.TemporaryDirectory(prefix="case_") as tmp:
        if cases.COPY:
            path = shutil.copytree(path, os.path.join(tmp, "case"), symlinks=True)
        arguments, where, *given = cases.command(program, path)
        env = {"PATH": "/usr/bin:/bin", "LC_ALL": "C", "HOME": where if cases.COPY else "/nonexistent", "GIT_CONFIG_NOSYSTEM": "1"}
        with open(os.path.join(tmp, "out"), "w+b") as out, open(os.path.join(tmp, "err"), "w+b") as err, \
                open(given[0] if given else os.devnull, "rb") as stdin:
            process = subprocess.Popen(arguments, cwd=where, env=env, stdin=stdin, stdout=out, stderr=err, start_new_session=True)
            try:
                status = process.wait(timeout)
            except subprocess.TimeoutExpired:
                return ["timed out", "", ""]
            finally:
                try:
                    os.killpg(process.pid, signal.SIGKILL)  # with whatever it started
                except ProcessLookupError:
                    pass
                process.wait()
            out.seek(0)
            err.seek(0)
            messages = err.read().decode("latin-1")
            if cases.MESSAGES != "exact":
                messages = "some" if messages and cases.MESSAGES == "any" else ""
            return [status, out.read().decode("latin-1"), messages]


def prepare(cases, kind, program, directory):
    """Make directory/cases and directory/expected, by running the original program."""
    os.makedirs(os.path.join(directory, "expected"))

    def make(numbered):
        number, (name, data) = numbered
        label = f"{number:03d}-" + re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40]
        path = os.path.join(directory, "cases", label)
        os.makedirs(path)
        cases.write(path, data)
        results = [run(cases, program, path) for _ in range(5)]
        if any(r != results[0] for r in results) or results[0][0] == "timed out":  # not a fair test
            shutil.rmtree(path)
            return label
        with open(os.path.join(directory, "expected", label + ".json"), "w") as f:
            json.dump(results[0], f)

    with concurrent.futures.ThreadPoolExecutor(WORKERS) as pool:
        return [label for label in pool.map(make, enumerate(cases.cases(kind))) if label]


def compare(cases, program, directory, stop=False):
    """Run every case, REPEATS times unless it should stop early. Returns (number of cases, [(name, expected, found)] for those that differ)."""
    names = sorted(os.listdir(os.path.join(directory, "cases")))
    failures = []

    def one(name):
        if stop and failures:
            return
        with open(os.path.join(directory, "expected", name + ".json")) as f:
            expected = json.load(f)
        # Ordinary cases take well under a second, and broken programs often loop.
        for _ in range(1 if stop else REPEATS):
            found = run(cases, program, os.path.join(directory, "cases", name), timeout=3 if stop else 10)
            if found != expected:
                failures.append((name, expected, found))
                break

    with concurrent.futures.ThreadPoolExecutor(WORKERS) as pool:
        list(pool.map(one, names))
    return len(names), sorted(failures)


def difference(expected, found):
    """Show the first place where two results differ."""
    for what, old, new in zip(("exit status", "output", "messages"), expected, found):
        if old != new:
            if what == "exit status":
                return f"{what} {new}, not {old}"
            at = next((i for i, (a, b) in enumerate(zip(old, new)) if a != b), min(len(old), len(new)))
            start = max(0, at - 30)
            return f"{what} differs at {at}: expected {old[start:at + 50]!r}\n{'':12}found {new[start:at + 50]!r}"


def main(args):
    sys.path.insert(0, HERE)
    import cases
    stop = "--stop" in args
    with tempfile.TemporaryDirectory(prefix="clean_") as clean:
        directory = os.getcwd()
        if "--clean" in args:
            from deletion_check import export
            export(directory, clean)
            directory = clean
        errors = build(cases, directory)
        if errors:
            print("The build failed:\n" + errors[-2000:])
            return 1
        limit()
        total, failures = compare(cases, os.path.join(directory, cases.PROGRAM), HERE, stop)
    for name, expected, found in failures[:1 if stop else 8]:
        print(f"FAIL cases/{name}: {difference(expected, found)}")
    if stop:
        return 1 if failures else 0
    if len(failures) > 8:
        print("Also failed: " + " ".join(name for name, _, _ in failures[8:])[:1500])
    print(f"{total - len(failures)} of {total} cases pass")
    from time_left import describe
    print(describe())
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
