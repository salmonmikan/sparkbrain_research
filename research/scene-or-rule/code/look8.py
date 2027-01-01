"""Counted after the run of experiment 8, no pass lines: what look6.py counts, for the 32 wirings
with exceptions; and, in the visits read at the end of stretches 5 to 8, how often the rest of now
came most when the scene was known and when it was not, and how often no rest came at all.

python research/scene-or-rule/code/look8.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
from typing import Any

import numpy as np
from look6 import look
from outgrow import PLANS, TRIES, won

HERE = Path(__file__).resolve().parents[1]
ARMS = ("twice", "firm")
BLOCKS = {"tenth": ("a", "b"), "none": ("none",)}


def split(rows: list[dict[str, Any]]) -> dict[str, float]:
    """known, unknown: the rest of now came most, by whether the ring of this scene went; silent:
    share of the cues after which none of the cue's three rests came in half of the tries;
    share_known: of the visits"""
    got: dict[str, list[float]] = {"known": [], "unknown": [], "silent": [], "share_known": []}
    for row in rows:
        plan = PLANS[row["part"]]
        for r in row["reads"]:
            part = (r["v"] - plan.first) // plan.then + 1
            if "third" in r or not r["late"] or part <= plan.times // 2:
                continue
            here = row["where"][r["v"]]
            knew = row["knew"][r["v"]]
            got["share_known"].append(float(knew))
            got["known" if knew else "unknown"] += won(row, r["hits"], here, part)
            came = np.array(r["hits"], float)[:, :, 0] / TRIES
            got["silent"] += [float(max(came[i, list(x)].mean() for x in row["rests"][i]) < 0.5)
                              for i in range(3)]  # fmt: skip
    return {k: float(np.mean(x)) for k, x in got.items()}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    got: dict[str, dict[str, float | None]] = {}
    for name, blocks in BLOCKS.items():
        rows = []
        for b in blocks:
            with gzip.open(a.results / f"exp8_{b}" / "raw.jsonl.gz", "rt") as f:
                rows += [json.loads(x) for x in f]
        for arm in ARMS:
            mine = [r for r in rows if r["arm"] == arm]
            both = look(mine) | split(mine)
            got[f"{name}_{arm}"] = {k: None if np.isnan(v) else v for k, v in both.items()}
    text = json.dumps(got, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
