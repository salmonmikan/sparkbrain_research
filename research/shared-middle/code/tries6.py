"""The small try with exceptions: except_now.py, one line per kind and part.

    python research/shared-middle/code/tries6.py research/shared-middle/results/tries6

Exploration on wirings that were already used: means with ± 1.96 standard errors, no verdict.
"own" is the end of the first orders: a lead above zero is right after part 1, below after part 2.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from tries import show

HOWS = ("move", "movex", "movey", "keep", "keepx")


def main(root: Path) -> None:
    paths = sorted((root / "exceptions").glob("topology*/summary.json"))
    rows = [r for r in map(json.loads, (p.read_text() for p in paths)) if r["usable"]]

    def get(q: str, k: str) -> np.ndarray:
        return np.array([r[f"{q}_{k}"][0] for r in rows])

    print("points: first end, changed end, lead, lead without the cells, sets")
    for k in (f"{h}{n}" for h in HOWS for n in (1, 2)):
        lead = get("lead_both", k)
        ends = [f"{100 * get(q, k).mean():5.1f}" for q in ("own_both", "other_both")]
        line = [*ends, show(lead), show(get("lead_off", k)), f"{get('sets', k).mean():4.1f}"]
        print(f"{k:7}", *line, f"below zero in {(lead < 0).sum()} of {len(rows)}")
    swing = {h: get("lead_both", f"{h}1") - get("lead_both", f"{h}2") for h in HOWS}
    for h in HOWS:
        print(f"{h:6} swing from part 1 to part 2:", show(swing[h]))
    for h in ("movex", "movey"):
        for n in (1, 2):
            gap = get("lead_both", f"{h}{n}") - get("lead_both", f"move{n}")
            print(f"{h}{n} - move{n}:", show(gap))
    print("swing, movex - keepx:", show(swing["movex"] - swing["keepx"]))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
