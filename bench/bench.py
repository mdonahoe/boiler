#!/usr/bin/env python3
"""
Benchmark for boiling a large project down to a few features.

    bench.py setup TASK ARM DIR     create DIR/workspace and print the agent prompt
    bench.py score TASK DIR         score the last commit in DIR/workspace
    bench.py audit TRANSCRIPT       report context use from an agent transcript
    bench.py calls TRANSCRIPT       list what the agent actually ran, in order
    bench.py history TASK DIR TRANSCRIPT    score every commit, with its time and cost

ARM is "raw" (no boil), "boil" or "boil_dev" (boil and its source). See README.md.
"""

import argparse
import datetime
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

BENCH_DIR = os.path.dirname(os.path.abspath(__file__))
BOILER_DIR = os.path.dirname(BENCH_DIR)
sys.path.insert(0, BOILER_DIR)

from tests.subset_rule import check_tree, list_files

C_LIKE = {".c", ".h", ".cc", ".cpp", ".hpp", ".rs", ".js", ".ts", ".go", ".java", ".swift", ".zig"}
HASH_LIKE = {".py", ".sh", ".mk", ".cmake", ".toml", ".yml", ".yaml", ".nix", ".rb"}
HASH_NAMES = {"Makefile", "CMakeLists.txt", "Dockerfile"}
# Not code: neither helps nor hurts the line count, but still counts as files.
NOT_CODE = {".md", ".txt", ".log", ".json", ".lock", ".svg", ".html", ".css"}

# Strings come first so that a comment marker inside one is left alone.
C_COMMENTS = re.compile(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|//[^\n]*|/\*.*?\*/', re.S)
HASH_COMMENTS = re.compile(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|(?:^|(?<=\s))#[^\n]*', re.M)

CACHE_DIR = os.environ.get("BOIL_BENCH_CACHE", os.path.expanduser("~/.cache/boil-bench"))


def load_task(name):
    with open(os.path.join(BENCH_DIR, "tasks", name + ".json")) as f:
        return json.load(f)


def git(directory, *args):
    subprocess.run(["git", *args], cwd=directory, check=True, stdout=subprocess.DEVNULL)


def count_code_lines(path, c_like=(), hash_like=()):
    """Lines that are neither blank nor only a comment. c_like and hash_like are extra extensions."""
    name, ext = os.path.basename(path), os.path.splitext(path)[1]
    if os.path.islink(path) or (ext in NOT_CODE and name not in HASH_NAMES):
        return 0
    with open(path, "rb") as f:
        data = f.read()
    if b"\0" in data:
        return 0
    text = data.decode("latin-1")

    def drop_comment(match):
        found = match.group(0)
        return "\n" * found.count("\n") if found[0] in "/#" else found

    if ext in C_LIKE or ext in c_like:
        text = C_COMMENTS.sub(drop_comment, text)
    elif ext in HASH_LIKE or ext in hash_like or name in HASH_NAMES:
        text = HASH_COMMENTS.sub(drop_comment, text)
    return sum(1 for line in text.split("\n") if line.strip())


def measure(directory, task):
    """Size of the code, with tests and vendored code kept out of the headline."""
    result = {"lines": 0, "files": 0, "vendored_lines": 0, "vendored_files": 0}
    for path in list_files(directory):
        if path in task["protected"]:
            continue
        prefix = "vendored_" if any(fnmatch.fnmatch(path, p) for p in task["vendored"]) else ""
        result[prefix + "files"] += 1
        result[prefix + "lines"] += count_code_lines(
            os.path.join(directory, path), task.get("c_like", ()), task.get("hash_like", ()))
    return result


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
    for path in task.get("add_files", []):
        shutil.copy(os.path.join(BOILER_DIR, path), directory)


def copy_boiler(directory):
    """Copy this repo for an agent to work on, without the benchmark and its answers."""
    os.makedirs(directory)
    export = subprocess.Popen(["git", "-C", BOILER_DIR, "archive", "HEAD"], stdout=subprocess.PIPE)
    subprocess.run(["tar", "x", "-C", directory, "--exclude=bench", "--exclude=.beads",
                    "--exclude=example_repos"], stdin=export.stdout, check=True)
    if export.wait() != 0:
        raise RuntimeError("could not export boiler")
    git(directory, "init", "-q")
    git(directory, "config", "user.name", "bench")
    git(directory, "config", "user.email", "bench@example.invalid")
    git(directory, "add", "-A", "-f")
    git(directory, "commit", "-qm", "boiler")


def reference(task_name, task):
    """
    Return a copy of the original for the hidden tests to build and run. It is kept, so
    that it is only built once. Rules are checked against a fresh copy instead.
    """
    path = os.path.join(CACHE_DIR, "reference-" + task_name)
    if not os.path.isdir(path):
        os.makedirs(CACHE_DIR, exist_ok=True)
        fresh = tempfile.mkdtemp(prefix="reference_", dir=CACHE_DIR)
        make_original(task, os.path.join(fresh, "tree"))
        os.rename(os.path.join(fresh, "tree"), path)
        os.rmdir(fresh)
    return path


def setup(task_name, arm, directory, context_budget, minutes):
    task = load_task(task_name)
    directory = os.path.abspath(directory)
    workspace, tools = os.path.join(directory, "workspace"), os.path.join(directory, "tools")
    os.makedirs(tools)
    make_original(task, workspace)
    git(workspace, "init", "-q")
    git(workspace, "config", "user.name", "bench")
    git(workspace, "config", "user.email", "bench@example.invalid")
    git(workspace, "add", "-A", "-f")
    git(workspace, "commit", "-qm", "original")
    if arm != "raw":
        shutil.copy(os.path.join(BOILER_DIR, "boil"), tools)
    if arm == "boil_dev":
        copy_boiler(os.path.join(tools, "boiler"))

    def read(name):
        with open(os.path.join(BENCH_DIR, name)) as f:
            return f.read()

    def bullets(items):
        return "\n".join("- " + item for item in items)

    limits, stopping = read("prompt_limited.md" if context_budget else "prompt_unlimited.md").split("\n----\n")
    prompt = read("prompt.md").replace("{limits}", limits.strip()).replace("{stopping}", stopping.strip())
    if not context_budget:
        for old, new in {"Only the last commit on the branch you start on is scored.": "Commits on the branch you start on are scored.",
                         "Stop while you still have budget, with": "Stop in good time, with"}.items():
            assert old in prompt
            prompt = prompt.replace(old, new)
    prompt = prompt.replace("{arm_instructions}", read(f"prompt_{arm}.md").strip())
    prompt = prompt.replace("{boil_guide}", read("prompt_boil.md").strip())
    for key, value in {
        "workspace": workspace,
        "tools": tools,
        "features": bullets(task["features"]),
        "not_needed": bullets(task["not_needed"]),
        "protected": ", ".join(f"`{p}`" for p in task["protected"]),
        "keep": ",".join(task["protected"] + sorted({p.split("/")[0] for p in task["vendored"]})),
        "vendored": ", ".join(f"`{p}`" for p in task["vendored"]) or "vendored code",
        "test_command": task["test_command"],
        "context_budget": f"{context_budget:,}",
        "minutes": str(minutes),
    }.items():
        prompt = prompt.replace("{" + key + "}", value)
    with open(os.path.join(directory, "prompt.md"), "w") as f:
        f.write(prompt)
    return prompt


def score(task_name, directory, before=None, commit=None, more=False):
    """Score a commit, or the last one before a time. more: run many more random hidden tests."""
    task = load_task(task_name)
    workspace = os.path.join(directory, "workspace")
    if not commit:
        find = ["git", "rev-list", "-1"] + ([f"--before={int(before)}"] if before else []) + ["HEAD"]
        commit = subprocess.run(find, cwd=workspace, check=True, capture_output=True, text=True).stdout.strip()

    with tempfile.TemporaryDirectory(prefix="bench_") as tmp:
        original, submission = os.path.join(tmp, "original"), os.path.join(tmp, "submission")
        make_original(task, original)
        os.makedirs(submission)
        archive = os.path.join(tmp, "submission.tar")
        git(workspace, "archive", "-o", archive, commit)
        subprocess.run(["tar", "xf", archive, "-C", submission], check=True)

        violations = check_tree(original, submission)
        for path in task["protected"]:
            with open(os.path.join(original, path), "rb") as f:
                expected = f.read()
            target = os.path.join(submission, path)
            if not os.path.exists(target):
                violations.append(f"{path}: protected file was deleted")
            else:
                with open(target, "rb") as f:
                    if f.read() != expected:
                        violations.append(f"{path}: protected file was changed")
        size, original_size = measure(submission, task), measure(original, task)

        # Test with the real test files even if the agent changed them.
        for path in task["protected"]:
            os.makedirs(os.path.dirname(os.path.join(submission, path)), exist_ok=True)
            shutil.copy(os.path.join(original, path), os.path.join(submission, path))
        visible = subprocess.run(["timeout", "-k", "5", "600", "sh", "-c", task["test_command"]],
                                 cwd=submission, capture_output=True, text=True)
        hidden = subprocess.run(
            [sys.executable, os.path.join(BOILER_DIR, task["hidden_tests"]),
             reference(task_name, task), submission]
            + (task["more_hidden_tests"] if more else []),
            capture_output=True, text=True, timeout=1800)
        if hidden.returncode != 0:
            raise RuntimeError("hidden tests crashed:\n" + hidden.stderr)

    return {
        "commit": commit,
        "valid": not violations and visible.returncode == 0,
        "violations": violations,
        "visible_tests_pass": visible.returncode == 0,
        "hidden_tests": json.loads(hidden.stdout),
        "size": size,
        "original_size": original_size,
    }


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


def history(task_name, directory, transcript, minutes, more):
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
        result = score(task_name, directory, commit=commit, more=more)
        hidden = result["hidden_tests"]
        points.append({
            "commit": commit[:10], "message": message, "minutes": round(elapsed, 1),
            "cost": round(sum(c for w, c in costs if w <= int(when))) if n else 0,
            "lines": result["size"]["lines"], "files": result["size"]["files"],
            "valid": result["valid"], "violations": result["violations"][:5],
            "passed": hidden["passed"], "total": hidden["total"], "failures": hidden["failures"],
        })
        print(json.dumps({k: v for k, v in points[-1].items() if k != "failures"}), file=sys.stderr, flush=True)
    last = max(when for when, _ in costs)
    return {"task": task_name, "points": points, "minutes": round((last - start) / 60, 1),
            "cost": round(sum(c for _, c in costs))}


def print_calls(transcript, width):
    """Print each tool call: minutes in, context used, seconds taken, and the command."""
    _, calls, info = read_steps(transcript)
    for begun, used, seconds, tool, text in calls:
        print(f"[{(begun - info['start']) / 60:5.1f}m {used // 1000:4}k {seconds:4.0f}s] "
              f"{tool}: {' '.join(text.split())[:width]}")


def limit_time(transcript, minutes, context_budget):
    """When the agent ran out of time or context, whichever came first."""
    steps, _, info = read_steps(transcript)
    limit = info["start"] + minutes * 60
    return min([limit] + [when for when, used in steps if used > context_budget])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("setup")
    p.add_argument("task")
    p.add_argument("arm", choices=["raw", "boil", "boil_dev"])
    p.add_argument("dir")
    p.add_argument("--context-budget", type=int, default=100_000, help="0 for no limit")
    p.add_argument("--minutes", type=int, default=30)
    p = commands.add_parser("score")
    p.add_argument("task")
    p.add_argument("dir")
    p.add_argument("--transcript", help="score the last commit made within the limits below")
    p.add_argument("--context-budget", type=int, default=100_000)
    p.add_argument("--minutes", type=float, default=30)
    p = commands.add_parser("audit")
    p.add_argument("transcript")
    p = commands.add_parser("calls")
    p.add_argument("transcript")
    p.add_argument("--width", type=int, default=300)
    p = commands.add_parser("history")
    p.add_argument("task")
    p.add_argument("dir")
    p.add_argument("transcript")
    p.add_argument("--minutes", type=float, default=60)
    p.add_argument("--more", action="store_true", help="run the task's larger set of hidden tests")
    args = parser.parse_args()

    if args.command == "setup":
        print(setup(args.task, args.arm, args.dir, args.context_budget, args.minutes))
    elif args.command == "score":
        before = None
        if args.transcript:
            before = limit_time(args.transcript, args.minutes, args.context_budget)
        print(json.dumps(score(args.task, args.dir, before), indent=2))
    elif args.command == "history":
        print(json.dumps(history(args.task, args.dir, args.transcript, args.minutes, args.more), indent=1))
    elif args.command == "audit":
        print(json.dumps(audit(args.transcript), indent=2))
    else:
        print_calls(args.transcript, args.width)


if __name__ == "__main__":
    main()
