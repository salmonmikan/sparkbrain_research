"""Experiment 7's tables for the note.

    python research/integration/code/look7.py research/integration/results/exp7/main \\
        research/integration/results/exp7/beside

Also writes judged.json next to the first, as look4.py does.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import both
import numpy as np
import whole
from look2 import cell

HOURS = (1, 2, 6, 12, 18, 24)
WHATS = {
    "just taught": "{}_taught_{}", "one hour after": "{}_hour_{}", "six hours after": "{}_six_{}",
    "once, just after": "{}_once_{}", "once, six hours after": "{}_oncesix_{}",
}  # fmt: skip


def across(x: np.ndarray) -> str:
    return cell(both.amount.interval(x, whole.LEVEL))


def main() -> None:
    at, others = Path(sys.argv[1]), Path(sys.argv[2])
    first = int(sys.argv[3]) if len(sys.argv) > 3 else whole.FIRST
    need = int(sys.argv[4]) if len(sys.argv) > 4 else whole.NEED
    rows = list(whole.good(both.cut(both.read(at), first, need)))
    beside = list(whole.good(both.cut(both.read(others), first, whole.FEW)))
    got = whole.verdict(rows, beside)
    arms = ("lasting", *whole.BESIDE)
    print(len(rows), "wirings,", len(beside), "of them with the forms beside")
    print("\nlines: lasting, |", ", ".join(whole.BESIDE))
    for h, said in got["verdict"].items():
        print(h, "h:", said["answer"], "calm", said["calm"], "with all", said["wirings_with_all"])
        for k, word in said["lines"].items():
            less = [cell(got[f"{k}_{a}"]) if f"{k}_{a}" in got else "" for a in whole.BESIDE]
            short = sum(r[f"{k}_lasting"] <= 0 for r in rows)
            own = cell(got[f"{k}_lasting"])
            print(f"| {k} | {own} {word}, {short} short | " + " | ".join(less) + " |")
    print("\nmust fail")
    for k, v in got.items():
        if k.startswith(("untaught_", "unchanged_")) and k.endswith("_lasting"):
            print(k, cell(v))
    print("\nwhat is there, young and then taught after", (1, 2, 5, 6, 11, 12, 18, 23, 24), "h")
    for what in whole.KINDS:
        for a in arms:
            young = cell(got[f"{what}_young_{a}"])
            for name, key in WHATS.items():
                keys = [f"{key.format(what, h)}_{a}" for h in (1, 2, 5, 6, 11, 12, 18, 23, 24)]
                if any(k in got for k in keys):
                    cells = [cell(got[k]) if k in got else "" for k in keys]
                    print(f"| {what}, {a}, {name} | {young} | " + " | ".join(cells) + " |")
    print("\nthe field at", HOURS)
    for a in arms:
        for k in ("hz_low", "hz_high", "fullest", "sparks"):
            x = [got[f"{k}_{h}_{a}"][0] for h in HOURS]
            print(a, k, [round(v, 2) for v in x])
        print(a, "every day's cues", [cell(got[f"cont_everyday_{h}_{a}"]) for h in HOURS])
        some = rows if a == "lasting" else beside
        count = np.array([r["lives"][a]["count"] for r in some], float).mean(0)
        for i, k in enumerate(("links", "sparks")):
            print(a, k, "after each hour", [round(float(x), 1) for x in count[:, i]])
            print(a, k, "18-24 h / 6-12 h", [round(x, 3) for x in got[f"ratio_{k}_24_{a}"]])
    print("\ndifferences, lasting less the other")
    for k, v in got.items():
        if "_less_" in k and k.split("_")[0] in ("learn", "memory1", "memory6", "adapt", "steady"):
            print(k, cell(v), "" if v[1] <= 0 <= v[2] else "clear")
    print("\nafterwards")
    for what in whole.KINDS:
        for x, y in (("taught_24", "young"), ("taught_24", "taught_1"), ("six_12", "taught_12"),
                     ("six_18", "taught_18"), ("hour_23", "taught_23")):  # fmt: skip
            gap = [r[f"{what}_{x}_lasting"] - r[f"{what}_{y}_lasting"] for r in rows]
            print(f"{what}, {x} - {y}", across(np.array(gap)))
    for k in ("adapt", "adapt_back"):
        gap = [r[f"{k}_24_lasting"] - r[f"{k}_1_lasting"] for r in rows]
        print(f"{k}, 24 - 1", across(np.array(gap)))
    said = {"yes": True, "no": False}
    judged = {
        f"lasting_{h}": {"goes_on": said.get(v["answer"])}
        | {k: said.get(w) for k, w in v["lines"].items()}
        for h, v in got["verdict"].items()
    }
    (at.parent / "judged.json").write_text(json.dumps(judged, indent=1) + "\n")


if __name__ == "__main__":
    main()
