#!/usr/bin/env python3
"""Say how much time is left. `bench.py start` writes clock.json when the agent begins."""

import json
import os
import time

CLOCK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "clock.json")


def describe(now=None):
    try:
        with open(CLOCK) as f:
            clock = json.load(f)
    except FileNotFoundError:
        return "The clock hasn't started"
    left = round(clock["start"] + clock["minutes"] * 60 - (now or time.time()))
    if left <= 0:
        return f"Time is up: {-left // 60}m {-left % 60:02d}s over. Later commits don't count"
    return f"Time left: {left // 60}m {left % 60:02d}s of {clock['minutes']}m"


if __name__ == "__main__":
    print(describe())
