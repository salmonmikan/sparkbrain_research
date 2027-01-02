"""Counted after the run of experiment 13, from the raw rows alone: no pass lines.

python research/scene-or-rule/code/look13.py [--results DIR] [--out OUT]

The first eight visits of the scene that came back with one rule changed. For each visit, over the
lives: how often the new rest comes most for the changed cue (new), the old one (was), the right
ones for the two other cues (same), and how often the seat that goes at the last touch has the
three rules of now (knew: the changed rule is in the seat). Then the same in visits 1 to 4 and 5 to
8, split by that (visits, not lives, are counted). And how many visits pass until the new rest first
comes most (never in the first eight: 8), with the 95% interval of the difference. And the
difference of the forms in visits 1-2, 3-4, 5-6 and 7-8, over the lives (two_by_two).
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
from typing import Any

import numpy as np
from judge4 import mean
from outgrow import PLANS, back, won

HERE = Path(__file__).resolve().parents[1]
ARMS = ("firm11", "kin11")
BLOCKS = ("a", "b", "c", "d")
KEYS = ("new", "was", "same", "knew")
FIRST = 8  # visits


def visits(row: dict[str, Any]) -> list[dict[str, float]]:
    plan, s = PLANS[row["part"]], row["gone_scene"]
    was, has = row["lives"][-2][s], row["lives"][-1][s]
    i = next(x for x in range(3) if was[x] != has[x])
    later = [r for r in row["reads"] if "third" not in r and back(plan, r["v"]) >= 0]
    mine = [r for r in later if row["where"][r["v"]] == s]
    got = []
    for r in mine[:FIRST]:
        now = won(row, r["hits"], s, plan.times + 1)
        got.append({"new": float(now[i]), "was": float(won(row, r["hits"], s, plan.times)[i]),
                    "same": float(np.mean(np.delete(now, i))),
                    "knew": float(row["knew"][r["v"]])})  # fmt: skip
    return got


def split(lives: list[list[dict[str, float]]]) -> dict[str, Any]:
    got: dict[str, Any] = {
        k: [round(float(np.mean([x[v][k] for x in lives if len(x) > v])), 3) for v in range(FIRST)]
        for k in KEYS
    }
    for when, at in (("soon", slice(0, 4)), ("then", slice(4, 8))):
        for known in (1.0, 0.0):
            mine = [v for x in lives for v in x[at] if v["knew"] == known]
            got[f"{when}_{'known' if known else 'not_known'}"] = {"visits": len(mine)} | {
                k: float(np.mean([v[k] for v in mine])) for k in KEYS[:3] if mine
            }
    return got


def wait(life: list[dict[str, float]]) -> float:
    return float(next((n for n, v in enumerate(life) if v["new"] > 0.5), FIRST))


def part(life: list[dict[str, float]], first: int, key: str) -> float:
    mine = [v[key] for v in life[first : first + 2]]
    return float(np.mean(mine)) if mine else np.nan


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    lives: dict[str, dict[int, list[dict[str, float]]]] = {arm: {} for arm in ARMS}
    for b in BLOCKS:
        with gzip.open(a.results / f"exp13_{b}" / "raw.jsonl.gz", "rt") as f:
            for x in f:
                r = json.loads(x)
                lives[r["arm"]][r["seed"]] = visits(r)
    got: dict[str, Any] = {arm: split(list(of.values())) for arm, of in lives.items()}
    waits = {arm: np.array([wait(of[s]) for s in sorted(of)]) for arm, of in lives.items()}
    got["wait"] = {arm: mean(x) for arm, x in waits.items()}
    got["wait"]["kin11-firm11"] = mean(waits["kin11"] - waits["firm11"])
    got["two_by_two"] = {
        k: [mean(np.array([part(lives["kin11"][s], v, k) - part(lives["firm11"][s], v, k)
                           for s in sorted(lives["kin11"])])) for v in range(0, FIRST, 2)]
        for k in KEYS
    }  # fmt: skip
    text = json.dumps(got, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
