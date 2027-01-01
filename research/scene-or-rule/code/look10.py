"""Counted after the run of experiment 10, from the raw rows alone: no pass lines.

python research/scene-or-rule/code/look10.py [--results DIR] [--out OUT]

For each form, over the 48 wirings: everything that look9 counts (visit by visit after the return),
and
pardons, per life: how many times a seat that was left got its wrongs taken back, and how many
      wrongs that were, before and while the scene was away
kept_all, kept_none: share of the lives in which the Sparks of all three pairs, or of no pair, live
      right before the return
seat: share of the lives in which the scene still has a seat then
And kind - firm of regain_first and away_told, per wiring, by how many more pairs lived in kind.
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
from typing import Any

import numpy as np
from look9 import look
from outgrow import PLANS, quantities

HERE = Path(__file__).resolve().parents[1]
ARMS = ("firm", "kind")
BLOCKS = ("a", "b")


def more(rows: list[dict[str, Any]]) -> dict[str, float]:
    lives, seats, done = [], [], []
    for row in rows:
        plan, q = PLANS[row["part"]], quantities(row)
        lives.append(q["away_lives"])
        seats.append(q["away_seat"])
        gone = row["began"][plan.first + plan.times * plan.then]
        p = row.get("pardons", [])
        done.append(
            [
                sum(1 for t, _ in p if t < gone),
                sum(n for t, n in p if t < gone),
                sum(1 for t, _ in p if t >= gone),
                sum(n for t, n in p if t >= gone),
            ]
        )
    d = np.mean(done, 0)
    return {"kept_all": float(np.mean(np.array(lives) > 0.99)),
            "kept_none": float(np.mean(np.array(lives) < 0.01)),
            "seat": float(np.mean(seats)),
            "pardons_before": d[0], "wrongs_before": d[1],
            "pardons_away": d[2], "wrongs_away": d[3]}  # fmt: skip


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    rows: dict[str, list[dict[str, Any]]] = {arm: [] for arm in ARMS}
    for b in BLOCKS:
        with gzip.open(a.results / f"exp10_{b}" / "raw.jsonl.gz", "rt") as f:
            for x in f:
                r = json.loads(x)
                rows[r["arm"]].append(r)
    got: dict[str, Any] = {arm: look(r) | more(r) for arm, r in rows.items()}
    groups: dict[str, list[list[float]]] = {}
    for f_row, k_row in zip(rows["firm"], rows["kind"], strict=True):
        f_q, k_q = quantities(f_row), quantities(k_row)
        gain = round(3 * (k_q["away_lives"] - f_q["away_lives"]))
        groups.setdefault(f"{gain:+d}", []).append(
            [k_q[k] - f_q[k] for k in ("regain_first", "away_told")])  # fmt: skip
    got["by_pairs_kept_more"] = {k: {"lives": len(v), "regain_first": float(np.mean(v, 0)[0]),
                                     "away_told": float(np.mean(v, 0)[1])}
                                 for k, v in sorted(groups.items())}  # fmt: skip
    text = json.dumps(got, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
