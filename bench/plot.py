#!/usr/bin/env python3
"""
Plot lines left against cost and time, from files written by `bench.py history`.

Usage: plot.py OUTPUT.svg TITLE ARM=FILE.json...

Each run is a stepped line that moves at each commit. Filled dots pass every hidden
test and follow the rules; hollow ones don't. Drawn by hand, so that it needs no
packages.
"""

import html
import json
import math
import sys

COLORS = {"raw": "#c2410c", "boil": "#1d4ed8", "guided": "#15803d"}
WIDTH, HEIGHT, LEFT, TOP, GAP = 470, 380, 70, 84, 90


def good(point):
    return point["valid"] and point["passed"] == point["total"]


def panel(x0, key, label, runs, scale, low, high):
    """Return the SVG for one chart. key is "cost" or "minutes"."""
    right = max(max(p[key] / scale for p in run["points"]) for _, run in runs) * 1.05
    bottom, top = math.log10(low), math.log10(high)

    def x(value):
        return x0 + LEFT + value / scale / right * (WIDTH - LEFT)

    def y(lines):
        return TOP + (top - math.log10(lines)) / (top - bottom) * HEIGHT

    out = []
    for lines in (10_000, 20_000, 50_000, 100_000, 200_000, 500_000, 1_000_000):
        if low <= lines <= high:
            out.append(f'<line x1="{x0 + LEFT}" x2="{x0 + WIDTH}" y1="{y(lines):.1f}" y2="{y(lines):.1f}" stroke="#e5e7eb"/>')
            out.append(f'<text x="{x0 + LEFT - 8}" y="{y(lines) + 4:.1f}" text-anchor="end">{lines:,}</text>')
    step = next(s for s in (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000) if right / s <= 7)
    for n in range(int(right / step) + 1):
        at = x(n * step * scale)
        out.append(f'<text x="{at:.1f}" y="{TOP + HEIGHT + 20}" text-anchor="middle">{n * step:,}</text>')
    out.append(f'<line x1="{x0 + LEFT}" x2="{x0 + WIDTH}" y1="{TOP + HEIGHT}" y2="{TOP + HEIGHT}" stroke="#6b7280"/>')
    out.append(f'<text x="{x0 + (LEFT + WIDTH) / 2}" y="{TOP + HEIGHT + 44}" text-anchor="middle">{label}</text>')
    for arm, run in runs:
        color, points = COLORS[arm], run["points"]
        path = f'M{x(points[0][key]):.1f},{y(points[0]["lines"]):.1f}'
        for p in points[1:]:
            path += f'H{x(p[key]):.1f}V{y(p["lines"]):.1f}'
        out.append(f'<path d="{path}" fill="none" stroke="{color}" stroke-width="1.5" opacity="0.55"/>')
        for p in points[1:]:
            title = f'{arm}: {p["lines"]:,} lines, {p["minutes"]} min, {p["passed"]}/{p["total"]}{"" if p["valid"] else ", invalid"}'
            out.append(f'<circle cx="{x(p[key]):.1f}" cy="{y(p["lines"]):.1f}" r="4.5" stroke="{color}" stroke-width="1.5" '
                       f'fill="{color if good(p) else "#ffffff"}"><title>{html.escape(title)}</title></circle>')
    return out


def main():
    output, title = sys.argv[1:3]
    runs = []
    for arg in sys.argv[3:]:
        arm, path = arg.split("=", 1)
        with open(path) as f:
            runs.append((arm, json.load(f)))
    lines = [p["lines"] for _, run in runs for p in run["points"]]
    low, high = min(lines) * 0.8, max(lines) * 1.15
    width = 2 * WIDTH + GAP + 20
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {TOP + HEIGHT + 60}" '
           'font-family="system-ui, sans-serif" font-size="12" fill="#374151">',
           '<rect width="100%" height="100%" fill="#ffffff"/>',
           f'<text x="16" y="26" font-size="16" font-weight="600" fill="#111827">{html.escape(title)}</text>']
    at = 16
    for arm, text in (("raw", "without boil"), ("boil", "with boil"), ("guided", "boil and guide")):
        if arm not in [name for name, _ in runs]:
            continue
        out.append(f'<line x1="{at}" x2="{at + 22}" y1="48" y2="48" stroke="{COLORS[arm]}" stroke-width="2"/>')
        out.append(f'<text x="{at + 28}" y="52">{text}</text>')
        at += 125
    for fill, text in (("#374151", "passes every hidden test"), ("#ffffff", "broken or breaks a rule")):
        out.append(f'<circle cx="{at + 5}" cy="48" r="4.5" fill="{fill}" stroke="#374151" stroke-width="1.5"/>')
        out.append(f'<text x="{at + 16}" y="52">{text}</text>')
        at += 185
    out.append(f'<text x="16" y="{TOP - 8}">Lines left (log scale)</text>')
    out += panel(0, "cost", "Cost so far, in thousands of input-token equivalents", runs, 1000, low, high)
    out += panel(WIDTH + GAP, "minutes", "Minutes", runs, 1, low, high)
    out.append("</svg>")
    with open(output, "w") as f:
        f.write("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
