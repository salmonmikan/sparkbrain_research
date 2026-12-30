"""Counted after the fact for notes/exp9_20261231.md: in the visits to scene 0 since its rule
changed, did the right scene stand? How is the new rule spread over wirings, and is it the ones
in which the scene was misheard or let go that are slow?

python research/rule-reversal/code/look9.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
from exp9 import HERE as WORLD
from exp9 import PLANS, quantities
from judge2 import HERE
from look3 import read
from run import boot

FIRST = 8  # visits


def visits(row: dict[str, Any]) -> tuple[np.ndarray, np.ndarray]:
    """Of the first visits to scene 0 since: heard right at the first cue? let go after that?"""
    where = np.array(row["where"])
    since = [v for v in np.flatnonzero(where == 0) if v >= WORLD.turns][:FIRST]
    stood = np.array(row["stood"]).reshape(len(where), -1)[since]
    return stood[:, 0] == 1, (stood[:, 0] == 1) & (stood.min(1) < 1)


def spread(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for arm in dict.fromkeys(r["arm"] for r in rows):
        mine = [r for r in rows if r["arm"] == arm]
        new = np.array([quantities(r)["new_8"] for r in mine])
        heard, let_go = (np.array(x) for x in zip(*(visits(r) for r in mine), strict=True))
        whole = (heard & ~let_go).sum(1)  # visits in which the right scene stood all along
        out[arm] = {
            "wirings": len(mine),
            "new_first_in": int((new > 2 / 3 - 1e-9).sum()),
            "old_first_in": int((new < 1 / 3 + 1e-9).sum()),
            "misheard_at_first": float(1 - heard.mean()),
            "let_go": float(let_go.mean()),
            "let_go_by_visit": let_go.mean(0).round(3).tolist(),
            "new_8_by_whole_visits": {
                name: {"wirings": int(at.sum()), "new_8": boot(new[at]) if at.any() else None}
                for name, at in (("8", whole == FIRST), ("6-7", (whole >= 6) & (whole < FIRST)),
                                 ("0-5", whole < 6))
            },
        }  # fmt: skip
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    rows = {x: [r for b in ("a", "b") for r in read(a.results / f"exp9_{x}_{b}")] for x in PLANS}
    text = json.dumps({x: spread(r) for x, r in rows.items()}, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
