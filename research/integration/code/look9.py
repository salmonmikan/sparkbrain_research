"""Experiment 9's tables for the note: as look7.py, and what was read with a place swapped.

    python research/integration/code/look9.py research/integration/results/exp9/main \\
        research/integration/results/exp9/beside
"""

from __future__ import annotations

from typing import Any

import look7
import numpy as np
import swap
import whole
from look2 import cell

HOURS = (1, 2, 5, 6, 11, 12, 18, 23, 24)


def parts(got: dict[str, Any], of: dict[str, Any]) -> None:
    print("\nread with one place of the touch swapped, after", HOURS, "h")
    for what in whole.KINDS:
        for a in ("alone", *swap.BESIDE):
            young = cell(got[f"{what}_part_young_{a}"])
            for when, key in look7.WHATS.items():
                keys = [f"{key.format(f'{what}_part', h)}_{a}" for h in HOURS]
                if any(k in got for k in keys):
                    cells = [cell(got[k]) if k in got else "" for k in keys]
                    print(f"| {what}, {a}, {when} | {young} | " + " | ".join(cells) + " |")
    for a in ("alone", *swap.BESIDE):
        cells = [cell(got[f"cont_part_everyday_{h}_{a}"]) for h in look7.HOURS]
        print(a, "every day's cues, a place swapped", cells)
    print("\nas planned, at 24 h, a place swapped")
    for what in whole.KINDS:
        for at in ("taught_24", "hour_23", "six_18"):
            x = got[f"{what}_part_{at}_alone"]
            print(what, at, cell(x), "comes" if x[1] > 0 else "cannot say that it comes")
            gap = [r[f"{what}_part_{at}_alone"] - r[f"{what}_{at}_alone"] for r in of["rows"]]
            print("  less whole cues", look7.across(np.array(gap)))


if __name__ == "__main__":
    look7.main("alone", swap.BESIDE, 13501, parts)
