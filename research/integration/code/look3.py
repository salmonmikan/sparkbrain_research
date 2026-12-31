"""Experiment 3's tables for the note, and what was only counted afterwards.

python research/integration/code/look3.py research/integration/results/exp3/main
"""

from __future__ import annotations

import sys
from pathlib import Path

import both
import gate
import numpy as np
from look2 import cell


def main() -> None:
    root = Path(sys.argv[1])
    rows = [r for r in both.cut(both.read(root), gate.FIRST, gate.NEED) if r["usable"]]
    got = gate.over_wirings(rows)

    def across(values: list[float]) -> str:
        return cell(both.amount.interval(np.array(values), gate.LEVEL))

    ats = ("young", "taught_1", "taught_2", "hour_1", "alone_1", "silent_1")
    for what in ("order", "cont"):
        print(f"\n{what}: " + ", ".join(ats))
        for a in gate.ARMS:
            keys = [f"{what}_{at}_{a}" for at in ats]
            print(f"| {a} | " + " | ".join(cell(got[k]) if k in got else "" for k in keys) + " |")
    print("\nlines")
    for h, words in gate.READ.items():
        for k in sum(words.values(), ()):
            print(f"| {k} | ", end="")
            for a in gate.ARMS:
                said = got["verdict"][f"{a}_{h}"]["lines"][k]
                print(f"{cell(got[f'{k}_{a}'])} {said} | ", end="")
            print()
    print("\nmust fail")
    for m in dict.fromkeys(gate.MUST_FAIL.values()):
        print(f"| {m} | " + " | ".join(cell(got[f"{m}_{a}"]) for a in gate.ARMS) + " |")
    for k, v in got["verdict"].items():
        print(k, v["answer"], "calm", v["calm"], "wirings with all", v["wirings_with_all"])
    print("\ndifferences that are clear")
    for k, v in got.items():
        if "_less_" in k and (v[1] > 0 or v[2] < 0):
            print(k, cell(v))
    print("\nthe field")
    for a in gate.ARMS:
        for h in gate.HOURS:
            of = {k: got[f"{k}_{h}_{a}"][0] for k in ("hz_high", "fullest", "grown", "sparks")}
            print(a, h, {k: round(v, 2) for k, v in of.items()})
    print("\nafterwards")
    for a in ("kept", "mended"):
        for what in ("order", "cont"):
            for x, y in (("taught_1", "young"), ("taught_2", "young"), ("hour_1", "taught_1")):
                gap = [r[f"{what}_{x}_{a}"] - r[f"{what}_{y}_{a}"] for r in rows]
                print(f"{a}: {what}, {x} - {y}", across(gap))
        for at in ("young", "taught_1", "taught_2"):
            # which way the fields run, whichever way they were taught
            lead = np.array([[np.subtract(*r["lives"][a][f"{at}_{w}"]["runs_on"])
                              for w in ("LMR", "RML")] for r in rows])  # fmt: skip
            same = (np.sign(lead).prod(1) > 0) & (np.abs(lead).min(1) > 0.1)
            print(f"{a}: {at}, fields running one way however taught {same.mean():.2f}")


if __name__ == "__main__":
    main()
