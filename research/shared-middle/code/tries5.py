"""The small tries on a continuation that changes back, and again and again: back.py and often.py.

    python research/shared-middle/code/tries5.py research/shared-middle/results/tries5

Exploration on wirings that were already used: means with ± 1.96 standard errors, no verdict.
"own" is the end of the first orders, so a lead below zero follows the changed ones.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from tries import show

KINDS = {
    "back": ("back1", "back4"),
    "often": (*(f"move{n}" for n in range(6)), "keep1", "keep4", "keep5"),
}


def main(root: Path) -> None:
    print("points: first end, changed end, lead, lead without the cells, by the cells, sets")
    for name, kinds in KINDS.items():
        rows = [
            json.loads(p.read_text()) for p in sorted((root / name).glob("topology*/summary.json"))
        ]
        got = {}
        for k in kinds if rows else ():
            own, other, lead, off, sets = (
                np.array([r[f"{q}_{k}"][0] for r in rows])
                for q in ("own_both", "other_both", "lead_both", "lead_off", "sets")
            )
            got[k] = lead
            line = [f"{100 * own.mean():5.1f} {100 * other.mean():5.1f}"]
            line += [show(lead), show(off), show(off - lead), f"{sets.mean():4.1f}"]
            print(f"{name:6} {k:6}", *line, f"below zero in {(lead < 0).sum()} of {len(rows)}")
        if "move5" in got:
            swing = {how: got[f"{how}4"] - got[f"{how}5"] for how in ("move", "keep")}
            print("swing from the 4th to the 5th change: move, keep, move - keep")
            print(*(show(x) for x in (*swing.values(), swing["move"] - swing["keep"])))
            print("lead after the 5th change - after the 1st:", show(got["move5"] - got["move1"]))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
