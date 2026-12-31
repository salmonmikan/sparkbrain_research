"""Experiment 2's tables for the note, and what was only counted afterwards.

python research/integration/code/look2.py research/integration/results/exp2/main
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import both
import numpy as np
from families import keep
from hour import ARMS, EXP2, PAIRS

ATS = ("taught", "alone", "new32", "again")
SHARES = ("order", "own", "other", "new_first")


def cell(x: list[float]) -> str:
    return f"{100 * x[0]:.0f} [{100 * x[1]:.0f}, {100 * x[2]:.0f}]"


def main() -> None:
    root = Path(sys.argv[1])
    rows = [r for r in both.cut(both.read(root), EXP2.first, EXP2.need) if r["usable"]]
    got = both.over_wirings(rows, EXP2)

    def across(values: list[float]) -> str:
        return cell(keep.amount.interval(np.array(values), both.LEVEL))

    for what in (*SHARES, "sparks", "grown", "hz", "alone_runs"):
        print(f"\n{what}")
        for arm in ARMS:
            keys = [f"{what}_{at}_{arm}" for at in ATS]
            form = cell if what in SHARES else "{0[0]:.2f}".format
            print(f"| {arm} | " + " | ".join(form(got[k]) if k in got else "" for k in keys) + " |")
    print()
    for k in PAIRS:
        print(f"{k:14}{cell(got[k]):>18}  up {got[f'up_{k}']} down {got[f'down_{k}']}")
    print(json.dumps(got["verdict"]))
    print("\nafterwards")
    for arm in ("kept", "as_is"):
        for a, b in (("alone", "taught"), ("again", "new32")):
            for what in ("order", "new_first"):
                gap = [r[f"{what}_{a}_{arm}"] - r[f"{what}_{b}_{arm}"] for r in rows]
                print(f"{arm}: {what}, {a} - {b}", across(gap))
    old = [r["new_first_alone_kept"] < 0.5 for r in rows]
    new = [r["new_first_again_kept"] > 0.5 for r in rows]
    held = [r["order_again_kept"] > r["order_taught_kept"] / 2 for r in rows]
    print(f"wirings (kept) of {len(rows)}: old rule first after an hour {sum(old)}, "
          f"new rule first at the end {sum(new)}, half the order at the end {sum(held)}, "
          f"all three {sum(map(all, zip(old, new, held, strict=True)))}")  # fmt: skip


if __name__ == "__main__":
    main()
