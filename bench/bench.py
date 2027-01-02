#!/usr/bin/env python3
"""
Benchmark for boiling a large project down to a few features.

    bench.py setup TASK ARM DIR     create DIR/workspace and DIR/tools, and print the agent's prompt
    bench.py start DIR              start the agent's clock: run this just before the agent
    bench.py score TASK DIR         score the last commit in DIR/workspace
    bench.py audit TRANSCRIPT       report context use from an agent transcript
    bench.py calls TRANSCRIPT       list what the agent actually ran, in order
    bench.py history TASK DIR TRANSCRIPT    score every commit, with its time and cost

ARM is "control", "advice" (what has worked before) or "boil" (the advice, and boil). Every
arm gets the same checks. See README.md.
"""

import argparse
import datetime
import fcntl
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

BENCH_DIR = os.path.dirname(os.path.abspath(__file__))
BOILER_DIR = os.path.dirname(BENCH_DIR)
sys.path[:0] = [BOILER_DIR, BENCH_DIR]

import feature_check as check
from size import measure
from tests.subset_rule import check_tree

CACHE_DIR = os.environ.get("BOIL_BENCH_CACHE", os.path.expanduser("~/.cache/boil-bench"))


def load_task(name):
    with open(os.path.join(BENCH_DIR, "tasks", name + ".json")) as f:
        return json.load(f)


def git(directory, *args):
    subprocess.run(["git", *args], cwd=directory, check=True, stdout=subprocess.DEVNULL)


def download(task):
    """Fetch the exact version a task names, once, and return its directory."""
    name = task["repository"].rstrip("/").split("/")[-1] + "-" + task["tag"]
    path = os.path.join(CACHE_DIR, name)
    if not os.path.isdir(path):
        os.makedirs(CACHE_DIR, exist_ok=True)
        subprocess.run(["git", "clone", "-q", "--depth", "1", "--branch", task["tag"], "-c", "advice.detachedHead=false",
                        task["repository"], path], cwd="/", check=True, env={**os.environ, "GIT_LFS_SKIP_SMUDGE": "1"})
    found = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=path, text=True).strip()
    if found != task["commit"]:
        raise RuntimeError(f"{task['tag']} is {found}, not {task['commit']}: the tag has moved")
    return path


def make_original(task, directory):
    """Create the project as the agent first sees it."""
    if "repository" in task:
        export = subprocess.Popen(["git", "-C", download(task), "archive", task["commit"]], stdout=subprocess.PIPE)
        os.makedirs(directory)
        subprocess.run(["tar", "x", "-C", directory], stdin=export.stdout, check=True)
        if export.wait() != 0:
            raise RuntimeError("could not export " + task["repository"])
    else:
        shutil.copytree(os.path.join(BOILER_DIR, task["source"]), directory, symlinks=True)
    if "prepare" in task:
        subprocess.run(["sh", os.path.join(BOILER_DIR, task["prepare"])], cwd=directory, check=True)


def kinds(task):
    """The kinds of cases a task is scored with. "held" are hidden cases, which only the first round had."""
    return ("check", "held") if task.get("hidden_cases", True) else ("check",)


def load_cases(task_name):
    path = os.path.join(BENCH_DIR, "tasks", task_name, "cases.py")
    spec = importlib.util.spec_from_file_location("cases_" + task_name.replace("-", "_"), path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def cached(name, make):
    """
    Return a directory in the cache, which make(path) fills the first time.

    It is made where it stays, as some cases hold absolute paths. A file beside it says that it
    is complete.
    """
    path = os.path.join(CACHE_DIR, name)
    os.makedirs(CACHE_DIR, exist_ok=True)
    with open(path + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not os.path.exists(path + ".done"):
            shutil.rmtree(path, ignore_errors=True)
            os.makedirs(path)
            make(path)
            open(path + ".done", "w").close()
    return path


def original_program(task_name, task, cases):
    """Build the original, once, and return the path of its program."""
    def make(path):
        make_original(task, os.path.join(path, "tree"))
        errors = check.build(cases, os.path.join(path, "tree"))
        if errors:
            raise RuntimeError("the original does not build:\n" + errors[-3000:])
    return os.path.join(cached("original-" + task_name, make), "tree", cases.PROGRAM)


def prepare_cases(task_name, task, cases, kind, directory):
    dropped = check.prepare(cases, kind, original_program(task_name, task, cases), directory)
    if dropped:
        print(f"left out {len(dropped)} cases that vary or time out: {' '.join(dropped)}", file=sys.stderr)


def frozen_hash():
    with open(os.path.join(BENCH_DIR, "frozen.json")) as f:
        return json.load(f)["sha256"]


def check_frozen(path):
    """Stop unless this is the boil that the round was approved with."""
    with open(path, "rb") as f:
        found = hashlib.sha256(f.read()).hexdigest()
    if found != frozen_hash():
        raise SystemExit(f"{path} isn't the frozen boil: its sha256 is {found}")


def setup(task_name, arm, directory, minutes):
    task, cases = load_task(task_name), load_cases(task_name)
    directory = os.path.abspath(directory)
    workspace, tools = os.path.join(directory, "workspace"), os.path.join(directory, "tools")
    os.makedirs(tools)
    make_original(task, workspace)
    git(workspace, "init", "-q")
    git(workspace, "config", "user.name", "bench")
    git(workspace, "config", "user.email", "bench@example.invalid")
    git(workspace, "add", "-A", "-f")
    git(workspace, "commit", "-qm", "original")
    for path in ("bench/feature_check.py", "bench/deletion_check.py", "bench/size.py", "bench/time_left.py", "tests/subset_rule.py") + (("boil",) if arm == "boil" else ()):
        shutil.copy(os.path.join(BOILER_DIR, path), tools)
    with open(os.path.join(BENCH_DIR, "tasks", task_name, "cases.py")) as f, open(os.path.join(tools, "cases.py"), "w") as g:
        code, found = re.subn(r', "held": \d+', "", f.read())  # the agent mustn't know the hidden cases
        if found != len(kinds(task)) - 1:
            raise RuntimeError("could not take the hidden seed out of cases.py")
        g.write(code)
    with open(os.path.join(tools, "deletion_check.json"), "w") as f:
        json.dump({"workspace": workspace, **{k: task[k] for k in ("vendored", "c_like", "hash_like") if k in task}}, f)
    with open(os.path.join(directory, "minutes"), "w") as f:
        f.write(str(minutes))
    prepare_cases(task_name, task, cases, "check", tools)

    def read(name):
        with open(os.path.join(BENCH_DIR, name)) as f:
            return f.read().strip()

    def bullets(items):
        return "\n".join("- " + item for item in items)

    prompt = read("prompt.md")
    if arm != "control":
        prompt += "\n\n" + read("prompt_advice.md")
    if arm == "boil":
        prompt += "\n\n" + read("prompt_boil.md")
    vendored = sorted({p.split("/")[0] for p in task["vendored"]})
    for key, value in {
        "workspace": workspace,
        "tools": tools,
        "features": bullets(task["features"]),
        "not_needed": bullets(task["not_needed"]),
        "keep": " --keep " + ",".join(vendored) if vendored else "",
        "vendored": ", ".join(f"`{p}`" for p in task["vendored"]) or "vendored code",
        "count": str(len(os.listdir(os.path.join(tools, "cases")))),
        "minutes": str(minutes),
    }.items():
        prompt = prompt.replace("{" + key + "}", value)
    with open(os.path.join(directory, "prompt.md"), "w") as f:
        f.write(prompt + "\n")
    return prompt


def start(directory):
    with open(os.path.join(directory, "minutes")) as f:
        clock = {"start": time.time(), "minutes": int(f.read())}
    with open(os.path.join(directory, "tools", "clock.json"), "w") as f:
        json.dump(clock, f)


def score(task_name, directory, commit="HEAD"):
    """Score a commit: the rules, the cases the agent had, and the hidden ones if the task has any."""
    task, cases = load_task(task_name), load_cases(task_name)
    workspace = os.path.join(directory, "workspace")
    result = {"commit": subprocess.check_output(["git", "rev-parse", commit], cwd=workspace, text=True).strip()}
    original = cached("source-" + task_name, lambda path: make_original(task, os.path.join(path, "tree")))
    with tempfile.TemporaryDirectory(prefix="bench_") as tmp:
        submission, archive = os.path.join(tmp, "submission"), os.path.join(tmp, "submission.tar")
        os.makedirs(submission)
        git(workspace, "archive", "-o", archive, result["commit"])
        subprocess.run(["tar", "xf", archive, "-C", submission], check=True)
        result["violations"] = check_tree(os.path.join(original, "tree"), submission)
        result["size"] = measure(submission, task)
        errors = check.build(cases, submission)
        for kind in kinds(task):
            at = cached(f"{kind}-{task_name}", lambda path: prepare_cases(task_name, task, cases, kind, path))
            if errors:
                result[kind] = {"passed": 0, "total": len(os.listdir(os.path.join(at, "cases"))), "failures": ["build failed: " + errors[-500:]]}
            else:
                total, failures = check.compare(cases, os.path.join(submission, cases.PROGRAM), at)
                result[kind] = {"passed": total - len(failures), "total": total, "failures": [name for name, _, _ in failures]}
    result["good"] = not result["violations"] and all(result[k]["passed"] == result[k]["total"] for k in kinds(task))
    return result


def read_steps(transcript):
    """
    Return (steps, calls, info) from an agent's transcript (JSONL).

    steps: (time, context tokens) for each model reply. The agent's first reply
    is the zero point for both, so built-in overhead isn't charged to the agent.
    calls: (time, context tokens, seconds taken, tool, text) for each tool call.
    """
    steps, calls, pending = [], [], {}
    usage_by_message, compacted = {}, False
    start = overhead = None
    context = 0
    with open(transcript) as f:
        for line in f:
            event = json.loads(line)
            if event.get("isCompactSummary") or event.get("subtype") == "compact_boundary":
                compacted = True
            message = event.get("message") or {}
            if not event.get("timestamp"):
                continue
            now = datetime.datetime.fromisoformat(event["timestamp"].replace("Z", "+00:00")).timestamp()
            usage = message.get("usage") or {}
            if event.get("type") == "assistant" and usage:
                used = sum(usage.get(k) or 0 for k in (
                    "input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
                if start is None:
                    start, overhead = now, used
                context = used - overhead
                usage_by_message[message.get("id")] = usage
                steps.append((now, context + (usage.get("output_tokens") or 0)))
            content = message.get("content")
            for block in content if isinstance(content, list) else []:
                if block.get("type") == "tool_use":
                    pending[block["id"]] = (now, context, block)
                elif block.get("type") == "tool_result" and block.get("tool_use_id") in pending:
                    begun, used, call = pending.pop(block["tool_use_id"])
                    text = call["input"].get("command") or json.dumps(call["input"])
                    calls.append((begun, used, now - begun, call["name"], text))
    info = {"start": start, "overhead": overhead, "compacted": compacted,
            "output_tokens": sum(u.get("output_tokens") or 0 for u in usage_by_message.values())}
    return steps, calls, info


def audit(transcript):
    """Summarize what an agent used, whether it was compacted, and whether it ran boil."""
    steps, calls, info = read_steps(transcript)
    outside, boil_runs, boil_seconds, own = set(), 0, 0, None
    for _, _, seconds, _, text in calls:
        outside.update(re.findall(r"/boiler/[\w./-]*", text))
        # Paths next to the agent's own directory, such as another run's.
        paths = re.findall(r"(/[\w./-]+)/(?:workspace|tools)\b", text)
        own = own or (paths[0] if paths else None)
        outside.update(p for p in paths if p != own)
        runs = len(re.findall(r"boil (?:--minimize|--search|--hard|python3|sh |make )", text))
        if runs:
            boil_runs += runs
            boil_seconds += seconds
    return {
        "minutes": round((steps[-1][0] - info["start"]) / 60, 1),
        "peak_context_tokens": max(used for _, used in steps),
        "overhead_tokens": info["overhead"],
        "output_tokens": info["output_tokens"],
        "compacted": info["compacted"],
        "tool_calls": len(calls),
        "boil_runs": boil_runs,
        "seconds_in_commands_with_boil": round(boil_seconds),
        "forbidden_paths_used": sorted(outside),
    }


# What each kind of token costs, relative to an input token.
PRICES = {"input_tokens": 1, "cache_creation_input_tokens": 1.25, "cache_read_input_tokens": 0.1, "output_tokens": 5}


def read_costs(transcript):
    """Return (time, cost) for each model reply, in input-token equivalents."""
    replies = {}
    with open(transcript) as f:
        for line in f:
            event = json.loads(line)
            message = event.get("message") or {}
            if event.get("type") == "assistant" and message.get("usage") and event.get("timestamp"):
                now = datetime.datetime.fromisoformat(event["timestamp"].replace("Z", "+00:00")).timestamp()
                first = replies.get(message.get("id"), (now,))[0]
                replies[message.get("id")] = (first, message["usage"])
    return [(when, sum(price * (usage.get(kind) or 0) for kind, price in PRICES.items()))
            for when, usage in replies.values()]


def history(task_name, directory, transcript, minutes):
    """Score every commit made in time."""
    costs = read_costs(transcript)
    start = min(when for when, _ in costs)
    log = subprocess.run(["git", "log", "--reverse", "--format=%H %ct %s"], cwd=os.path.join(directory, "workspace"),
                         check=True, capture_output=True, text=True).stdout.splitlines()
    points = []
    for n, line in enumerate(log):
        commit, when, message = line.split(" ", 2)
        elapsed = max(0, int(when) - start) / 60 if n else 0
        if elapsed > minutes:
            break
        result = score(task_name, directory, commit)
        points.append({
            "commit": commit[:10], "message": message, "minutes": round(elapsed, 1),
            "cost": round(sum(c for w, c in costs if w <= int(when))) if n else 0,
            "lines": result["size"]["lines"], "files": result["size"]["files"], "good": result["good"],
            "violations": result["violations"][:5], **{k: result[k] for k in ("check", "held") if k in result},
        })
        print(json.dumps({k: v for k, v in points[-1].items() if k not in ("check", "held")}
                         | {k: f"{points[-1][k]['passed']}/{points[-1][k]['total']}" for k in ("check", "held") if k in points[-1]}), file=sys.stderr, flush=True)
    last = max(when for when, _ in costs)
    return {"task": task_name, "points": points, "minutes": round((last - start) / 60, 1),
            "cost": round(sum(c for _, c in costs))}


def print_calls(transcript, width):
    """Print each tool call: minutes in, context used, seconds taken, and the command."""
    _, calls, info = read_steps(transcript)
    for begun, used, seconds, tool, text in calls:
        print(f"[{(begun - info['start']) / 60:5.1f}m {used // 1000:4}k {seconds:4.0f}s] "
              f"{tool}: {' '.join(text.split())[:width]}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("setup")
    p.add_argument("task")
    p.add_argument("arm", choices=["control", "advice", "boil"])
    p.add_argument("dir")
    p.add_argument("--minutes", type=int, default=15)
    p = commands.add_parser("start")
    p.add_argument("dir")
    p = commands.add_parser("score")
    p.add_argument("task")
    p.add_argument("dir")
    p = commands.add_parser("audit")
    p.add_argument("transcript")
    p = commands.add_parser("calls")
    p.add_argument("transcript")
    p.add_argument("--width", type=int, default=300)
    p = commands.add_parser("history")
    p.add_argument("task")
    p.add_argument("dir")
    p.add_argument("transcript")
    p.add_argument("--minutes", type=float, default=15)
    args = parser.parse_args()

    if args.command == "setup":
        print(setup(args.task, args.arm, args.dir, args.minutes))
    elif args.command == "start":
        start(args.dir)
    elif args.command == "score":
        print(json.dumps(score(args.task, args.dir), indent=2))
    elif args.command == "history":
        print(json.dumps(history(args.task, args.dir, args.transcript, args.minutes), indent=1))
    elif args.command == "audit":
        print(json.dumps(audit(args.transcript), indent=2))
    else:
        print_calls(args.transcript, args.width)


if __name__ == "__main__":
    main()
