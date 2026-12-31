"""The small tries on a continuation that changes: changed.py, let_go.py and longer.py side by side.

    python research/shared-middle/code/tries4.py research/shared-middle/results/tries4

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
    "changed": ("none", "once", "again", "placed"),
    "let_go": ("move", "reborn"),
    "longer2": ("none", "once", "move"),
    "longer4": ("none", "once", "move"),
}


def main(root: Path) -> None:
    print("points: first end, changed end, lead, lead without the cells, by the cells")
    for name, kinds in KINDS.items():
        rows = [
            json.loads(p.read_text()) for p in sorted((root / name).glob("topology*/summary.json"))
        ]
        for k in kinds if rows else ():
            own, other, lead, off = (
                np.array([r[f"{q}_{k}"][0] for r in rows])
                for q in ("own_both", "other_both", "lead_both", "lead_off")
            )
            line = [f"{100 * own.mean():5.1f} {100 * other.mean():5.1f}"]
            line += [show(lead), show(off), show(off - lead)]
            print(f"{name:8} {k:7}", *line, f"below zero in {(lead < 0).sum()} of {len(rows)}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
