"""Experiment 4's tables for the note, and what was only counted afterwards.

    python research/integration/code/look4.py research/integration/results/exp4/main

Also writes judged.json next to that directory: per form and hour, each line of the plan, and
"goes_on" for all of them together (true, false; null: undecided, or the line is no use).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import both
import gate
import numpy as np
from look2 import cell
from regate import ARMS, MEND


def main() -> None:
    root = Path(sys.argv[1])
    need = int(sys.argv[2]) if len(sys.argv) > 2 else gate.NEED
    rows = [r for r in both.cut(both.read(root), MEND.first, need) if r["usable"]]
    got = gate.over_wirings(rows, MEND)
    print(len(rows), "wirings")

    def across(values: list[float]) -> str:
        return cell(both.amount.interval(np.array(values), gate.LEVEL))

    ats = ("young", "taught_1", "taught_2", "hour_1", "alone_1", "silent_1")
    for what in ("order", "middle", "links", "cont"):
        print(f"\n{what}: " + ", ".join(ats))
        for a in ARMS:
            keys = [f"{what}_{at}_{a}" for at in ats]
            print(f"| {a} | " + " | ".join(cell(got[k]) if k in got else "" for k in keys) + " |")
    print("\nlines")
    for h, words in gate.READ.items():
        for k in sum(words.values(), ()):
            said = [got["verdict"][f"{a}_{h}"]["lines"][k] for a in ARMS]
            print(
                f"| {k} | "
                + " | ".join(
                    f"{cell(got[f'{k}_{a}'])} {s}" for a, s in zip(ARMS, said, strict=True)
                )
                + " |"
            )
    print("\nmust fail")
    for m in dict.fromkeys(gate.MUST_FAIL.values()):
        print(f"| {m} | " + " | ".join(cell(got[f"{m}_{a}"]) for a in ARMS) + " |")
    for k, v in got["verdict"].items():
        print(k, v["answer"], "calm", v["calm"], "wirings with all", v["wirings_with_all"])
    said = {"yes": True, "no": False}
    judged = {
        k: {"goes_on": said.get(v["answer"])} | {x: said.get(w) for x, w in v["lines"].items()}
        for k, v in got["verdict"].items()
    }
    (root.parent / "judged.json").write_text(json.dumps(judged, indent=1) + "\n")
    print("\ndifferences")
    for k, v in got.items():
        if "_less_" in k:
            print(k, cell(v), "" if v[1] <= 0 <= v[2] else "clear")
    print("\nthe field")
    for a in ARMS:
        for h in gate.HOURS:
            of = {k: got[f"{k}_{h}_{a}"][0] for k in ("hz_high", "fullest", "grown", "sparks")}
            print(a, h, {k: round(v, 2) for k, v in of.items()})
    print("\nafterwards")
    for a in ARMS:
        for x, y in (("taught_1", "young"), ("taught_2", "young"), ("hour_1", "taught_1")):
            for what in ("order", "cont"):
                gap = [r[f"{what}_{x}_{a}"] - r[f"{what}_{y}_{a}"] for r in rows]
                print(f"{a}: {what}, {x} - {y}", across(gap))
        for at in ("young", "taught_1", "taught_2", "hour_1"):
            # one way of one wiring at a time: does the end taught come more than half the time
            seen = [r["lives"][a][f"{at}_{w}"]["runs_on"] for r in rows for w in ("LMR", "RML")]
            ways = np.subtract(*np.array(seen).T) * np.tile([1, -1], len(rows))
            print(f"{a}: {at}, taught ways that lead by over 50 points {(ways > 0.5).mean():.2f},"
                  f" by under 10 {(ways < 0.1).mean():.2f}")  # fmt: skip


if __name__ == "__main__":
    main()
