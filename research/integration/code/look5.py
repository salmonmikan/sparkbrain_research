"""Experiment 5's tables for the note, and what was only counted afterwards.

    python research/integration/code/look5.py research/integration/results/exp5/main

Also writes judged.json next to that directory, as look4.py does.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import both
import gate
import numpy as np
from days import SIX
from look2 import cell


def main(exp: gate.Setup = SIX, full: tuple[str, ...] = ("ready", "off")) -> None:
    """``full``: the forms whose every hour has pairs of its own."""
    root = Path(sys.argv[1])
    need = int(sys.argv[2]) if len(sys.argv) > 2 else gate.NEED
    rows = [r for r in both.cut(both.read(root), exp.first, need) if r["usable"]]
    got = gate.over_wirings(rows, exp)
    print(len(rows), "wirings")

    def across(values: list[float]) -> str:
        return cell(both.amount.interval(np.array(values), gate.LEVEL))

    ats = ("young", "taught_1", "taught_2", "taught_5", "taught_6")
    ats += ("hour_1", "hour_5", "silent_1", "silent_5")
    for what in ("order", "middle", "links", "cont"):
        print(f"\n{what}: " + ", ".join(ats))
        for a in exp.arms:
            keys = [f"{what}_{at}_{a}" for at in ats]
            print(f"| {a} | " + " | ".join(cell(got[k]) if k in got else "" for k in keys) + " |")
    print("\nlines")
    for h, words in gate.lines_at(exp.hours).items():
        for k in sum(words.values(), ()):
            said = [got["verdict"][f"{a}_{h}"]["lines"][k] for a in exp.arms]
            cells = [f"{cell(got[f'{k}_{a}'])} {s}" for a, s in zip(exp.arms, said, strict=True)]
            print(f"| {k} | " + " | ".join(cells) + " |")
    print("\nmust fail")
    for m in dict.fromkeys(gate.must_fail(exp.hours).values()):
        print(f"| {m} | " + " | ".join(cell(got[f"{m}_{a}"]) for a in exp.arms) + " |")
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
    for a in exp.arms:
        for h in exp.hours:
            of = {k: got[f"{k}_{h}_{a}"][0] for k in ("hz_high", "fullest", "grown", "sparks")}
            print(a, h, {k: round(v, 2) for k, v in of.items()})
    print("\nwhat is left of each past hour's own pairs")
    for a in full:
        for h in exp.taught:
            lives = [[z["old"] - z["bare_old"] for z in r["lives"][a][f"left_{h}"]] for r in rows]
            for past, x in enumerate(np.array(lives).T, 1):
                print(f"{a}: at {h} h, of hour {past}", across(list(x)))
    print("\nafterwards")
    pairs = [(f"taught_{h}", "young") for h in exp.taught]
    pairs += [("taught_6", "taught_1"), ("hour_1", "taught_1"), ("hour_5", "taught_5")]
    for a in exp.arms:
        for x, y in pairs:
            for what in ("order", "cont"):
                gap = [r[f"{what}_{x}_{a}"] - r[f"{what}_{y}_{a}"] for r in rows]
                print(f"{a}: {what}, {x} - {y}", across(gap))
        gap = [r[f"adapt_6_{a}"] - r[f"adapt_1_{a}"] for r in rows]
        print(f"{a}: adapt, 6 - 1", across(gap))


if __name__ == "__main__":
    main()
