"""Experiment 1's tables for the note, and what was only counted afterwards.

python research/integration/code/look1.py research/integration/results/exp1/main
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import both
import numpy as np
from families import keep

ATS = ("taught", "alone", "new16", "new32")


def cell(x: list[float]) -> str:
    return f"{100 * x[0]:.0f} [{100 * x[1]:.0f}, {100 * x[2]:.0f}]"


def main() -> None:
    root = Path(sys.argv[1])
    rows = [r for r in both.cut(both.read(root), both.FIRST, both.NEED) if r["usable"]]
    got = both.over_wirings(rows, both.EXP1)

    def across(values: list[float]) -> str:
        return cell(keep.amount.interval(np.array(values), both.LEVEL))

    for what in ("order", "own", "other", "new_first", "sparks", "grown", "hz", "alone_runs"):
        print(f"\n{what}")
        for arm in both.ARMS:
            keys = [f"{what}_{at}_{arm}" for at in ATS]
            form = cell if what in ("order", "own", "other", "new_first") else "{0[0]:.2f}".format
            print(f"| {arm} | " + " | ".join(form(got[k]) if k in got else "" for k in keys) + " |")
    print()
    for k in (*both.PAIRS, "half"):
        print(f"{k:14}{cell(got[k]):>18}  up {got[f'up_{k}']} down {got[f'down_{k}']}")
    print(json.dumps(got["verdict"]))
    print("\nafterwards")
    drop = [r["order_new32_both"] - r["order_alone_both"] for r in rows]
    print("both: order, new32 - alone", across(drop))
    for a, b in (("no_sparks", "same_rule"), ("silent", "same_rule"), ("neither", "no_sparks")):
        gap = [r[f"order_new32_{a}"] - r[f"order_new32_{b}"] for r in rows]
        print(f"order at new32, {a} - {b}", across(gap))
    kept = [r["order_alone_both"] - r["order_taught_both"] for r in rows]
    print("both: order, alone - taught", across(kept))
    held = [r["half"] > 0 for r in rows]
    new = [r["new_first_new32_both"] > 0.5 for r in rows]
    print(f"wirings: half the order {sum(held)}, new rule first {sum(new)}, ", end="")
    print(f"both {sum(h and n for h, n in zip(held, new, strict=True))} of {len(rows)}")


if __name__ == "__main__":
    main()
