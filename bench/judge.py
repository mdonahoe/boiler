#!/usr/bin/env python3
"""
Decide whether boil helped, by the rules in the plan of round 2. Written before any run.

    judge.py RUN.json...             judge a whole round: 4 runs for each task and group
    judge.py --blocks 2 RUN.json...  after two blocks: should the round stop early?
    judge.py --order NAME...         the order in which to consider these projects

RUN.json is the run.json that proctor.py writes. Leave out void runs.

In each task every boil run is compared with every advice run. A tie is half a win.
- size: the run's result, the fewest lines of any valid commit. The untouched project counts too.
- cost and time: when the run first had a valid commit at or under the target, which is 1.5 times
  the median result of the task's runs. A run that never gets there loses to any that does.
"""

import argparse
import hashlib
import json
import os
import statistics

BLOCKS = 4  # a block has one run of each task and group
NEEDED = {"cost": 25, "time": 16, "size": 16}
CLEARLY = {"size": 25}
STOP_AT = 1  # wins on size after two blocks


def order(names, binary_hash):
    return sorted(names, key=lambda name: hashlib.sha256((name + binary_hash).encode()).hexdigest())


def result(run):
    return min(p["lines"] for p in run["points"] if p["good"])


def reached(run, target, what):
    """The cost or minutes at the first valid commit at or under the target, or None."""
    return next((p[what] for p in run["points"] if p["good"] and p["lines"] <= target), None)


def wins(ours, theirs):
    """How many pairs ours win. Less is better, and None is worst."""
    def one(a, b):
        a, b = (float("inf") if x is None else x for x in (a, b))
        return 0.5 if a == b else float(a < b)
    return sum(one(a, b) for a in ours for b in theirs)


def judge(runs, blocks=BLOCKS):
    targets, found, per_task, pairs = {}, dict.fromkeys(NEEDED, 0), {}, 0
    tasks = sorted({run["task"] for run in runs})
    for task in tasks:
        groups = {arm: [r for r in runs if r["task"] == task and r["arm"] == arm] for arm in ("advice", "boil")}
        for arm, members in groups.items():
            if len(members) != blocks:
                raise ValueError(f"{task}, {arm}: expected {blocks} runs, found {len(members)}")
        target = targets[task] = 1.5 * statistics.median(result(r) for r in groups["advice"] + groups["boil"])
        measures = {
            "cost": lambda r: reached(r, target, "cost"),
            "time": lambda r: reached(r, target, "minutes"),
            "size": result,
        }
        per_task[task] = {k: wins(*([f(r) for r in groups[arm]] for arm in ("boil", "advice"))) for k, f in measures.items()}
        for what, n in per_task[task].items():
            found[what] += n
        pairs += blocks**2
    answer = {"pairs": pairs, "targets": targets, "wins": found, "wins_by_task": per_task}
    if blocks < BLOCKS:
        answer["stop"] = found["size"] <= STOP_AT
    elif all(found[k] >= n for k, n in NEEDED.items()):
        answer["verdict"] = "clearly helps" if all(found[k] >= n for k, n in CLEARLY.items()) else "helps"
    else:
        answer["verdict"] = "not shown"
    return answer


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("names", nargs="+")
    parser.add_argument("--blocks", type=int, default=BLOCKS, choices=[2, BLOCKS])
    parser.add_argument("--order", action="store_true")
    args = parser.parse_args()
    if args.order:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "frozen.json")) as f:
            print("\n".join(order(args.names, json.load(f)["sha256"])))
        return
    runs = []
    for name in args.names:
        with open(name) as f:
            runs.append(json.load(f))
    print(json.dumps(judge(runs, args.blocks), indent=1))


if __name__ == "__main__":
    main()
