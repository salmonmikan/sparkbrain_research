"""Counted after the run of experiment 12, from the raw rows alone: no pass lines.

python research/scene-or-rule/code/look12.py [--results DIR] [--out OUT]

The first and the second visit after the return, at the third touch, split by where the field
stood: in the seat that had the scene's rules when it came back (right), in another or in none
(wrong). For each: how many lives, how often the rest of now comes most for the cue not yet heard
in this visit; whole (nothing silenced), cut, other (see the plan), and whole - cut with its 95%
interval. usual: the same share in the lives' ordinary visits before the scene went away.
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
from typing import Any

import numpy as np
from judge4 import mean
from outgrow import PLANS, back, quantities, won

HERE = Path(__file__).resolve().parents[1]
ARMS = ("firm11", "kin11")
BLOCKS = ("a", "b", "c", "d")
HOW = {"whole": "hits", "cut": "cut", "other": "other"}


def moments(row: dict[str, Any]) -> list[dict[str, Any]]:
    plan, s = PLANS[row["part"]], row["gone_scene"]
    rules = {(i, x) for i, x in enumerate(row["lives"][-1][s])}
    seats = [e for e, on in row["seats"][plan.times + 1] if {tuple(p) for p in on} == rules]
    return [
        {"visit": 1 + back(plan, r["v"]) // 2, "right": r["stood"] in seats}
        | {k: won(row, r[x], s, plan.times)[r["third"]] for k, x in HOW.items()}
        for r in row["reads"]
        if "cut" in r
    ]


def split(rows: list[dict[str, Any]]) -> dict[str, Any]:
    every, got = [m for r in rows for m in moments(r)], {}
    for visit in (1, 2):
        for right in (True, False):
            mine = [m for m in every if m["visit"] == visit and m["right"] == right]
            got[f"visit{visit}_{'right' if right else 'wrong'}"] = (
                {"lives": len(mine)}
                | {k: float(np.mean([m[k] for m in mine])) for k in HOW if mine}
                | ({"whole-cut": mean(np.array([m["whole"] - m["cut"] for m in mine]))}
                   if len(mine) > 1 else {})
            )  # fmt: skip
    usual = [quantities(r).get("third", np.nan) for r in rows]
    return got | {"usual": mean(np.array(usual, float))}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    rows: dict[str, list[dict[str, Any]]] = {arm: [] for arm in ARMS}
    for b in BLOCKS:
        with gzip.open(a.results / f"exp12_{b}" / "raw.jsonl.gz", "rt") as f:
            for x in f:
                r = json.loads(x)
                rows[r["arm"]].append(r)
    text = json.dumps({arm: split(rs) for arm, rs in rows.items()}, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
