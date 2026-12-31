#!/usr/bin/env python3
"""
Benchmark for boiling a large project down to a few features.

    bench.py setup TASK ARM DIR     create DIR/workspace and print the agent prompt
    bench.py score TASK DIR         score the last commit in DIR/workspace
    bench.py audit TRANSCRIPT       report context use from an agent transcript

ARM is "raw" (no boil) or "boil". See README.md.
"""

import argparse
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


def load_task(name):
    with open(os.path.join(BENCH_DIR, "tasks", name + ".json")) as f:
        return json.load(f)


def git(directory, *args):
    subprocess.run(["git", *args], cwd=directory, check=True, stdout=subprocess.DEVNULL)


def count_code_lines(path):
    """Lines that are neither blank nor only a comment."""
    name, ext = os.path.basename(path), os.path.splitext(path)[1]
    if ext in NOT_CODE and name not in HASH_NAMES:
        return 0
    with open(path, "rb") as f:
        data = f.read()
    if b"\0" in data:
        return 0
    text = data.decode("latin-1")

    def drop_comment(match):
        found = match.group(0)
        return "\n" * found.count("\n") if found[0] in "/#" else found

    if ext in C_LIKE:
        text = C_COMMENTS.sub(drop_comment, text)
    elif ext in HASH_LIKE or name in HASH_NAMES:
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
        result[prefix + "lines"] += count_code_lines(os.path.join(directory, path))
    return result


def setup(task_name, arm, directory, context_budget, minutes):
    task = load_task(task_name)
    directory = os.path.abspath(directory)
    workspace, tools = os.path.join(directory, "workspace"), os.path.join(directory, "tools")
    os.makedirs(tools)
    shutil.copytree(os.path.join(BOILER_DIR, task["source"]), workspace)
    git(workspace, "init", "-q")
    git(workspace, "config", "user.name", "bench")
    git(workspace, "config", "user.email", "bench@example.invalid")
    git(workspace, "add", "-A", "-f")
    git(workspace, "commit", "-qm", "original")
    if arm == "boil":
        shutil.copy(os.path.join(BOILER_DIR, "boil"), tools)

    def read(name):
        with open(os.path.join(BENCH_DIR, name)) as f:
            return f.read()

    def bullets(items):
        return "\n".join("- " + item for item in items)

    prompt = read("prompt.md").replace("{arm_instructions}", read(f"prompt_{arm}.md").strip())
    for key, value in {
        "workspace": workspace,
        "tools": tools,
        "features": bullets(task["features"]),
        "not_needed": bullets(task["not_needed"]),
        "protected": ", ".join(f"`{p}`" for p in task["protected"]),
        "vendored": ", ".join(f"`{p}`" for p in task["vendored"]) or "vendored code",
        "test_command": task["test_command"],
        "context_budget": f"{context_budget:,}",
        "minutes": str(minutes),
    }.items():
        prompt = prompt.replace("{" + key + "}", value)
    with open(os.path.join(directory, "prompt.md"), "w") as f:
        f.write(prompt)
    return prompt


def score(task_name, directory):
    task = load_task(task_name)
    source = os.path.join(BOILER_DIR, task["source"])
    workspace = os.path.join(directory, "workspace")

    with tempfile.TemporaryDirectory(prefix="bench_") as tmp:
        original, submission = os.path.join(tmp, "original"), os.path.join(tmp, "submission")
        shutil.copytree(source, original)
        os.makedirs(submission)
        archive = os.path.join(tmp, "submission.tar")
        git(workspace, "archive", "-o", archive, "HEAD")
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
        visible = subprocess.run(task["test_command"], shell=True, cwd=submission,
                                 capture_output=True, text=True, timeout=600)
        hidden = subprocess.run(
            [sys.executable, os.path.join(BOILER_DIR, task["hidden_tests"]), original, submission],
            capture_output=True, text=True, timeout=600)
        if hidden.returncode != 0:
            raise RuntimeError("hidden tests crashed:\n" + hidden.stderr)

    return {
        "valid": not violations and visible.returncode == 0,
        "violations": violations,
        "visible_tests_pass": visible.returncode == 0,
        "hidden_tests": json.loads(hidden.stdout),
        "size": size,
        "original_size": original_size,
    }


def audit(transcript):
    """Summarize an agent's transcript (JSONL): context use and whether it was compacted."""
    peak = output = calls = 0
    compacted = False
    outside, times, usage_by_message = set(), [], {}
    with open(transcript) as f:
        for line in f:
            event = json.loads(line)
            if event.get("timestamp"):
                times.append(event["timestamp"])
            if event.get("isCompactSummary") or event.get("subtype") == "compact_boundary":
                compacted = True
            if event.get("type") != "assistant":
                continue
            message = event["message"]
            usage_by_message[message.get("id")] = message.get("usage") or {}
            for block in message.get("content") or []:
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    calls += 1
                    text = json.dumps(block["input"])
                    outside.update(re.findall(r"/boiler/[\w./-]*", text))
    # One message can span several transcript lines; count its usage once.
    for usage in usage_by_message.values():
        peak = max(peak, sum(usage.get(k) or 0 for k in (
            "input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "output_tokens")))
        output += usage.get("output_tokens") or 0
    return {
        "peak_context_tokens": peak,
        "output_tokens": output,
        "tool_calls": calls,
        "compacted": compacted,
        "started": min(times, default=None),
        "finished": max(times, default=None),
        "forbidden_paths_used": sorted(outside),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("setup")
    p.add_argument("task")
    p.add_argument("arm", choices=["raw", "boil"])
    p.add_argument("dir")
    p.add_argument("--context-budget", type=int, default=100_000)
    p.add_argument("--minutes", type=int, default=30)
    p = commands.add_parser("score")
    p.add_argument("task")
    p.add_argument("dir")
    p = commands.add_parser("audit")
    p.add_argument("transcript")
    args = parser.parse_args()

    if args.command == "setup":
        print(setup(args.task, args.arm, args.dir, args.context_budget, args.minutes))
    elif args.command == "score":
        print(json.dumps(score(args.task, args.dir), indent=2))
    else:
        print(json.dumps(audit(args.transcript), indent=2))


if __name__ == "__main__":
    main()
