#!/usr/bin/env python3
"""
Everything around one timed run that needs no judgement.

    proctor.py before TASK ARM DIR              set up and check the run, and print what to do next
    python3 DIR/start.py                        start the clock: run this together with the agent
    proctor.py after DIR TRANSCRIPT OUT         score the run and collect its results in OUT

With --hide-boiler, `before` empties this repository's folder once the run is ready, so that the
agent can't find the hidden cases or earlier results in it. It prints how to get it back, which
`after` needs. It refuses if anything in the repository isn't on the remote.

With --push, `after` commits OUT and pushes it to the current branch. OUT must be in this repository.
"""

import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

BENCH_DIR = os.path.dirname(os.path.abspath(__file__))
BOILER_DIR = os.path.dirname(BENCH_DIR)
sys.path[:0] = [BOILER_DIR, BENCH_DIR]

import bench
import feature_check as check

GIVEN = {"feature_check.py", "deletion_check.py", "size.py", "time_left.py", "subset_rule.py", "cases.py"}
LICENSE = re.compile(r"(?:^|/)(?:licen[sc]e|copying|copyright|notice|authors)[^/]*$", re.I)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]*\w")
KEY = re.compile(r"sk-ant-|gh[pousr]_\w{20}|BEGIN [A-Z ]*PRIVATE KEY")
START = '''"""Start this run's clock."""
import json, os, time
here = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(here, "tools", "clock.json"), "w") as f:
    json.dump({"start": time.time(), "minutes": MINUTES}, f)
print("The clock is running.")
'''


def output(*command, cwd=None):
    return subprocess.run(command, cwd=cwd or BOILER_DIR, check=True, stdout=subprocess.PIPE, text=True).stdout.strip()


def step(text):
    print("-- " + text, file=sys.stderr, flush=True)


def busy():
    """The share of the processors in use over two seconds."""
    def read():
        with open("/proc/stat") as f:
            times = [int(n) for n in f.readline().split()[1:9]]
        return sum(times), times[3] + times[4]
    total, idle = read()
    time.sleep(2)
    total_now, idle_now = read()
    return 1 - (idle_now - idle) / max(1, total_now - total)


def wait_until_idle(limit=60):
    """A run that shares the processors can't be compared with the others."""
    end = time.time() + limit
    while busy() > 0.1:
        if time.time() > end:
            top = output("ps", "-eo", "pid,pcpu,etimes,args", "--sort=-pcpu").splitlines()[:6]
            raise SystemExit("The machine is busy. Stop what is running, then run this again:\n" + "\n".join(top))


def describe_machine():
    with open("/proc/cpuinfo") as f:
        model = re.search(r"model name\s*:\s*(.*)", f.read())
    with open("/proc/meminfo") as f:
        memory = int(re.search(r"MemTotal:\s*(\d+)", f.read()).group(1))
    return {"processors": os.cpu_count(), "processor": model.group(1) if model else None,
            "memory_gb": round(memory / 2**20, 1), "compiler": output("gcc", "--version").splitlines()[0]}


def time_builds(cases, workspace, times=3):
    """Build the original in clean copies, to compare one machine with another."""
    seconds = []
    for _ in range(times):
        with tempfile.TemporaryDirectory(prefix="speed_") as tmp:
            copy = shutil.copytree(workspace, os.path.join(tmp, "copy"), symlinks=True)
            begun = time.time()
            errors = check.build(cases, copy)
            seconds.append(round(time.time() - begun, 2))
            if errors:
                raise SystemExit("The original does not build:\n" + errors[-2000:])
    return seconds


def remote_copy():
    """Return (address, branch, commit) to get this exact repository back from, or stop."""
    if output("git", "status", "--porcelain") or output("git", "stash", "list"):
        raise SystemExit("Won't hide boiler: it has changes that aren't committed.")
    if output("git", "log", "--branches", "--not", "--remotes", "--oneline"):
        raise SystemExit("Won't hide boiler: it has commits that aren't pushed.")
    commit = output("git", "rev-parse", "HEAD")
    for line in output("git", "ls-remote", "--heads", "origin").splitlines():
        found, ref = line.split("\t")
        if found == commit:
            return output("git", "remote", "get-url", "origin"), ref.removeprefix("refs/heads/"), commit
    raise SystemExit("Won't hide boiler: no branch on the remote is at this commit.")


def empty(directory):
    """Delete what is in a folder but keep the folder, as the session may be running in it."""
    for entry in list(os.scandir(directory)):
        shutil.rmtree(entry.path) if entry.is_dir(follow_symlinks=False) else os.remove(entry.path)


def before(args):
    directory = os.path.abspath(args.dir)
    if directory.startswith(BOILER_DIR + os.sep):
        raise SystemExit("DIR must be outside this repository.")
    if os.path.exists(directory):
        raise SystemExit(f"{directory} already exists. Each run needs a new one.")
    copy = remote_copy() if args.hide_boiler else None
    if args.arm == "boil":
        boil = os.path.join(BOILER_DIR, "boil")
        if args.boil:
            shutil.copy(args.boil, boil)
        else:
            step("building boil")
            subprocess.run(["make", "frozen-boil"], cwd=BOILER_DIR, check=True, stdout=subprocess.DEVNULL)
        bench.check_frozen(boil)
    step("preparing the project and its cases")
    begun = time.time()
    bench.setup(args.task, args.arm, directory, args.minutes)
    took = round(time.time() - begun)
    workspace, tools = os.path.join(directory, "workspace"), os.path.join(directory, "tools")
    step("checking that the untouched project passes")
    result = subprocess.run([sys.executable, os.path.join(tools, "feature_check.py"), "--clean"], cwd=workspace,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if result.returncode:
        raise SystemExit("The untouched project fails its check:\n" + result.stdout[-2000:])
    if output("git", "status", "--porcelain", cwd=workspace):
        raise SystemExit("The workspace isn't clean after the check.")
    step("timing the build")
    info = {"task": args.task, "arm": args.arm, "minutes": args.minutes,
            "boiler_commit": output("git", "rev-parse", "HEAD"), "setup_seconds": took,
            "machine": describe_machine(),
            "build_seconds": time_builds(bench.load_cases(args.task), workspace)}
    with open(os.path.join(directory, "proctor.json"), "w") as f:
        json.dump(info, f, indent=1)
    with open(os.path.join(directory, "start.py"), "w") as f:
        f.write(START.replace("MINUTES", str(args.minutes)))
    shutil.rmtree(os.path.join(bench.CACHE_DIR, "held-" + args.task), ignore_errors=True)
    if os.path.exists(done := os.path.join(bench.CACHE_DIR, f"held-{args.task}.done")):
        os.remove(done)
    step("waiting for the machine to be idle")
    wait_until_idle()
    if copy:
        empty(BOILER_DIR)
    print(f"""Ready. In one message, run
    python3 {directory}/start.py
and start the agent in the background with exactly this prompt:
    Your task is described in {directory}/prompt.md. Read that file first, all of it, and then do what it says. The clock is already running.
Then run nothing until it has finished.""")
    if copy:
        address, branch, commit = copy
        print(f"""This repository's folder is now empty. After the run, get it back with
    git clone -q --branch {branch} {address} {BOILER_DIR} && git -C {BOILER_DIR} checkout -q {commit}""")


def ancestors():
    """This program and those that started it, which mustn't be stopped."""
    found, pid = set(), os.getpid()
    while pid > 1:
        found.add(pid)
        with open(f"/proc/{pid}/stat") as f:
            pid = int(f.read().rsplit(")", 1)[1].split()[1])
    return found


def stop_leftovers(directory):
    """Stop programs that the run left behind: those whose program or folder is in it."""
    stopped, keep = [], ancestors()
    for pid in filter(str.isdigit, os.listdir("/proc")):
        if int(pid) in keep:
            continue
        try:
            places = [os.readlink(f"/proc/{pid}/{link}") for link in ("exe", "cwd")]
            if any(place.startswith(directory + os.sep) for place in places):
                with open(f"/proc/{pid}/cmdline") as f:
                    command = f.read().replace("\0", " ").strip()[:100]
                os.kill(int(pid), signal.SIGKILL)
                stopped.append(command)
        except OSError:
            pass  # it has ended, or isn't ours
    return stopped


def read_transcript(path):
    """Return (the agent's final report, the names of the files it wrote itself)."""
    report, names = "", set()
    with open(path) as f:
        for line in f:
            event = json.loads(line)
            content = (event.get("message") or {}).get("content")
            for block in content if event.get("type") == "assistant" and isinstance(content, list) else []:
                if block.get("type") == "text":
                    report = block["text"]
                elif block.get("type") == "tool_use":
                    given = block["input"]
                    if block["name"] == "SubagentHandback":
                        report = max((v for v in given.values() if isinstance(v, str)), key=len, default=report)
                    if "content" in given and "file_path" in given:
                        names.add(os.path.basename(given["file_path"]))
                    names.update(os.path.basename(path.strip("'\"")) for path in
                                 re.findall(r"cat\s*>\s*(\S+\.(?:py|sh|pl|awk|c))\s*<<", given.get("command") or ""))
    return report, names - GIVEN


def copy_scripts(tools, names, originals, destination):
    """Copy the scripts the agent wrote, leaving out its drafts of the project's own files."""
    found = set()
    for folder, folders, files in os.walk(tools):
        folders[:] = sorted(set(folders) - {"cases", "expected", ".git"})
        for name in sorted((set(files) & names) - originals - found):
            os.makedirs(destination, exist_ok=True)
            shutil.copy(os.path.join(folder, name), destination)
            found.add(name)


def find_private(directory):
    """Look for what shouldn't be made public in the text files of OUT."""
    found = []
    for folder, _, files in os.walk(directory):
        for name in files:
            if name.endswith(".gz") or "original-licenses" in folder:
                continue
            with open(os.path.join(folder, name), errors="replace") as f:
                for n, line in enumerate(f, 1):
                    if KEY.search(line) or any(not m.endswith(".invalid") for m in EMAIL.findall(line)):
                        found.append(f"{os.path.relpath(os.path.join(folder, name), directory)}:{n}")
    return found


def collect(info, directory, transcript, out):
    workspace = os.path.join(directory, "workspace")
    step("scoring every commit")
    history = bench.history(info["task"], directory, transcript, info["minutes"])
    report, names = read_transcript(transcript)
    first, *commits = history["points"]
    os.makedirs(os.path.join(out, "commits"))
    for n, point in enumerate(commits, 1):
        output("git", "archive", "--format=tar.gz", "-o",
               os.path.join(out, "commits", f"{n:02}-{point['minutes']}.tar.gz"), point["commit"], cwd=workspace)
    before_run = output("git", "ls-tree", "-r", "--name-only", first["commit"], cwd=workspace).splitlines()
    for path in filter(LICENSE.search, before_run):
        target = os.path.join(out, "original-licenses", path)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "wb") as f:
            subprocess.run(["git", "show", f"{first['commit']}:{path}"], cwd=workspace, check=True, stdout=f)
    copy_scripts(os.path.join(directory, "tools"), names, {os.path.basename(p) for p in before_run},
                 os.path.join(out, "agent-scripts"))
    with open(os.path.join(out, "report.md"), "w") as f:
        f.write(report.strip() + "\n")
    good = [p for p in commits if p["good"]]
    result = {**info, "audit": bench.audit(transcript), "cost": history["cost"],
              "best": min(good, key=lambda p: p["lines"]) if good else None, "points": history["points"]}
    with open(os.path.join(out, "run.json"), "w") as f:
        json.dump(result, f, indent=1)
    return result


def after(args):
    directory, out = os.path.abspath(args.dir), os.path.abspath(args.out)
    if os.path.exists(out):
        raise SystemExit(f"{out} already exists.")
    with open(os.path.join(directory, "proctor.json")) as f:
        info = json.load(f)
    branch = None
    if args.push:
        branch = output("git", "branch", "--show-current")
        if not branch or branch in ("main", "master"):
            raise SystemExit("Won't push: switch to the branch meant for this run first.")
        if not out.startswith(BOILER_DIR + os.sep):
            raise SystemExit("Won't push: OUT isn't in this repository.")
    info["left_running"] = stop_leftovers(directory)
    result = collect(info, directory, args.transcript, out)
    private = find_private(out)
    print(json.dumps({k: result[k] for k in ("task", "arm", "cost", "best", "left_running", "build_seconds", "audit")}, indent=1))
    if private:
        print("These lines may hold an address or a key. Look at them before making OUT public:\n  " + "\n  ".join(private))
    if branch and private:
        raise SystemExit("Not pushed.")
    if branch:
        output("git", "add", "-f", "--", out)
        output("git", "commit", "-qm", f"Benchmark run: {info['task']}, {info['arm']}", "--", out)
        output("git", "push", "-q", "-u", "origin", branch)
        print("Pushed to " + branch)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("before")
    p.add_argument("task")
    p.add_argument("arm", choices=["control", "advice", "boil"])
    p.add_argument("dir")
    p.add_argument("--minutes", type=int, default=15)
    p.add_argument("--hide-boiler", action="store_true")
    p.add_argument("--boil", help="use this copy of the frozen boil, where building it gives another file")
    p = commands.add_parser("after")
    p.add_argument("dir")
    p.add_argument("transcript")
    p.add_argument("out")
    p.add_argument("--push", action="store_true")
    args = parser.parse_args()
    before(args) if args.command == "before" else after(args)


if __name__ == "__main__":
    main()
