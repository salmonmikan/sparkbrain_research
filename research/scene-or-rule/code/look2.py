"""Counted after the run of experiment 2, for the note only: no pass line uses it.

python research/scene-or-rule/code/look2.py [--results DIR] [--out OUT]

alive   Sparks alive at the end of every stretch (0: before any change), the mean over wirings.
        The ends are placed by the share of visits done, so they are off by some seconds.
behind  lives of ``keep`` in which a scene of now had no seat at the end of some stretch after the
        first change, or the last stretches were not all followed by the same seat
known   how often the same seat followed a change, apart for changes to a rest that another scene
        has at that time and for all others: [share, number of changes]
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
from typing import Any

import numpy as np
from often import PLANS, quantities

HERE = Path(__file__).resolve().parents[1]


def alive(row: dict[str, Any]) -> list[int]:
    plan, ms = PLANS[row["part"]], 1000 * len(row["hz"])
    n = plan.first + plan.times * plan.then
    ends = [ms * (plan.first + k * plan.then) / n for k in range(plan.times + 1)]
    return [sum(t <= e and (died is None or died > e) for t, _, died, _ in row["births"])
            for e in ends]  # fmt: skip


def known(rows: list[dict[str, Any]]) -> dict[str, list[float]]:
    same: dict[str, list[float]] = {"another_scene_has_it": [], "none_has_it": []}
    for r in rows:
        q = quantities(r)
        for k, (s, i) in enumerate(r["changes"], 1):
            others = [x[i] for j, x in enumerate(r["lives"][k - 1]) if j != s]
            name = "another_scene_has_it" if r["lives"][k][s][i] in others else "none_has_it"
            same[name].append(q[f"same_{k}"])
    return {k: [round(float(np.mean(x)), 4), len(x)] for k, x in same.items()}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    rows = []
    for b in ("a", "b"):
        with gzip.open(a.results / f"exp2_{b}" / "raw.jsonl.gz", "rt") as f:
            rows += [json.loads(x) for x in f]
    got: dict[str, Any] = {"alive": {}, "known": {}, "behind": []}
    for arm in PLANS["often"].arms:
        mine = np.array([alive(r) for r in rows if r["arm"] == arm], float)
        got["alive"][arm] = mine.mean(0).round(1).tolist()
        if not arm.endswith("_calm"):
            got["known"][arm] = known([r for r in rows if r["arm"] == arm])
    for r in rows:
        q = quantities(r)
        times = PLANS[r["part"]].times
        lost = [k for k in range(1, times + 1) if not q[f"all_{k}"]]
        if r["arm"] == "keep" and (lost or q["same_late"] < 1):
            got["behind"].append({"seed": r["seed"], "no_seat_after": lost,
                                  **{k: q[k] for k in ("same_late", "stands_late", "many_8")},
                                  "let_go": len(r["gone"])})  # fmt: skip
    text = json.dumps(got, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
