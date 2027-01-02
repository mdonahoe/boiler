#!/usr/bin/env python3
"""
Measure boil alone, without a subject: run it in the same way on a fresh copy of each project.

    gate.py BOIL OUT PROJECT...     [--minutes 8] [--runs 1]

It runs the dead level for at most 2 minutes, then the blocks level again and again until the time is up
or nothing more goes, and scores the result. OUT gets a log and a git bundle of the result for each run, and results.jsonl.
Nothing else may run meanwhile.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BENCH = [sys.executable, os.path.join(HERE, "bench.py")]


def measure(boil, project, minutes, log):
    with tempfile.TemporaryDirectory(prefix="gate_") as tmp:
        place = os.path.join(tmp, "run")
        subprocess.run(BENCH + ["setup", project, "control", place], check=True, stdout=subprocess.DEVNULL)
        workspace, tools = os.path.join(place, "workspace"), os.path.join(place, "tools")
        check = [sys.executable, os.path.join(tools, "feature_check.py"), "--stop"]
        started = time.time()
        steps = []
        level = "dead"
        while True:
            left = minutes * 60 - (time.time() - started)
            if left < 20:
                break
            limit = min(left, 120) if level == "dead" else left
            begin = time.time()
            result = subprocess.run([boil, "--minimize", "--level", level, "--time", f"{int(limit)}s"] + check, cwd=workspace,
                                    env=dict(os.environ, BOIL_VERBOSE="1"), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, errors="replace")
            log.write(f"=== {level}, {int(limit)}s\n{result.stdout}\n")
            log.flush()
            done = re.search(r"^Done: (\d+) lines", result.stdout, re.M)
            steps.append([level, round(time.time() - begin), int(done[1]) if done else None])
            if result.returncode or (level != "dead" and "Nothing more can be removed" in result.stdout):
                break
            level = "blocks"
        used = time.time() - started
        subprocess.run("git add -A && git commit -qm boil", shell=True, cwd=workspace, check=True)
        subprocess.run(["git", "bundle", "create", "-q", os.path.abspath(log.name)[:-4] + ".bundle", "HEAD"], cwd=workspace, check=True)
        score = json.loads(subprocess.run(BENCH + ["score", project, place], check=True, stdout=subprocess.PIPE).stdout)
        return {"project": project, "lines": score["size"]["lines"], "files": score["size"]["files"],
                "valid": not score["violations"] and score["check"]["passed"] == score["check"]["total"],
                "violations": score["violations"][:5], "check": score["check"],
                "seconds": round(used), "steps": steps}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("boil")
    parser.add_argument("out")
    parser.add_argument("projects", nargs="+")
    parser.add_argument("--minutes", type=float, default=8)
    parser.add_argument("--runs", type=int, default=1)
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)
    boil = os.path.join(args.out, "boil")
    shutil.copy(args.boil, boil)
    boil = os.path.abspath(boil)
    for run in range(1, args.runs + 1):
        for project in args.projects:
            with open(os.path.join(args.out, f"{project}-{run}.log"), "w") as log:
                result = dict(measure(boil, project, args.minutes, log), run=run)
            print(json.dumps(result), flush=True)
            with open(os.path.join(args.out, "results.jsonl"), "a") as results:
                results.write(json.dumps(result) + "\n")


if __name__ == "__main__":
    main()
