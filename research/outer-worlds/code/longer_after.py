"""Checks added after experiment 5's run (no lines): numbers the plan did not ask for.

1. The two narrow lines at 240 s came out differently on experiment 4's wirings (P2 met, P3 not)
   and on experiment 5's (P3 met, P2 not). Pool both sets (64 wirings) and look again.
2. How the number of direction-preferring cells and the read-out change with age, wiring by
   wiring (3840 s minus 240 s).

    python research/outer-worlds/code/longer_after.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import pilot  # noqa: E402

HERE = Path(__file__).resolve().parents[1] / "results"
POOLED = (("prefer_both", "B", "S"), ("lean_left_minus_right_side", "H", "B"),
          ("lean_left_minus_right_side", "H", "S"), ("drop_own_minus_other", "B", "S"),
          ("drop_own_minus_other", "H", "S"), ("lean", "R", "L"))  # fmt: skip
AGED = ("prefer_any", "prefer_both", "order_read", "drop_control")


def column(per: dict, world: str, metric: str) -> np.ndarray:
    return np.array([per[world][s][metric] for s in sorted(per[world])])


def main() -> None:
    four = json.loads((HERE / "exp4" / "summary.json").read_text())["first30"]
    five = json.loads((HERE / "exp5" / "summary.json").read_text())
    young, old, table = five["age240"], five["age3840"], {}
    for metric, a, b in POOLED:
        gap = np.concatenate([column(p, a, metric) - column(p, b, metric) for p in (four, young)])
        table[f"pooled240__{metric}__{a}_minus_{b}"] = [round(x, 4) for x in pilot.interval(gap)]
    for metric in AGED:
        for world in "RLBHS":
            gap = column(old, world, metric) - column(young, world, metric)
            key = f"age3840_minus_age240__{metric}__{world}"
            table[key] = [round(x, 4) for x in pilot.interval(gap)]
    out = {"what": "post hoc, no lines: 240 s pooled over experiment 4 and 5 (64 wirings); "
                   "change with age per world", "mean_low_high": table}  # fmt: skip
    (HERE / "exp5" / "after.json").write_text(json.dumps(out, indent=1) + "\n")
    for key, (mean, lo, hi) in table.items():
        print(f"{key} {mean:.3f} [{lo:.3f}, {hi:.3f}]")


if __name__ == "__main__":
    main()
