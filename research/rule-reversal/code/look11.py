"""Counted after the fact for notes/exp11_20261231.md: what becomes of the rests that fail nearly
every time, are there new ones, in how many wirings does it help, and where are more scenes
misheard?

python research/rule-reversal/code/look11.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
from exp11 import PLANS, STUCK, leads, quantities
from judge2 import HERE
from look3 import read
from look10 import fails
from look10 import stuck as counted


def by_arm(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    return {a: sorted((r for r in rows if r["arm"] == a), key=lambda r: r["seed"])
            for a in dict.fromkeys(r["arm"] for r in rows)}  # fmt: skip


def spread(rows: list[dict[str, Any]]) -> dict[str, Any]:
    arms = by_arm(rows)
    fail = {a: np.array([fails(r)[0] for r in mine]) for a, mine in arms.items()}
    bad = {a: f.sum(1) >= STUCK for a, f in fail.items()}
    q = {a: [quantities(r) for r in mine] for a, mine in arms.items()}
    # the third of the rests that the field without born units is most against, from plain's lives
    lead = np.array([leads(r) for r in arms["plain"]])
    against = lead <= np.quantile(lead, 1 / 3)
    out: dict[str, Any] = {}
    for a, mine in arms.items():
        gap = {k: np.array([x[k] - y[k] for x, y in zip(q[a], q["plain"], strict=True)])
               for k in ("stuck", "right", "misheard")}  # fmt: skip
        out[a] = {
            "unchanged_scenes": counted(mine),
            "stuck_of_those_stuck_in_plain": [int((bad[a] & bad["plain"]).sum()),
                                              int(bad["plain"].sum())],
            "newly_stuck": int((bad[a] & ~bad["plain"]).sum()),
            "fails_where_the_field_is_against": float(fail[a].mean(1)[against].mean()),
            "fails_elsewhere": float(fail[a].mean(1)[~against].mean()),
            "ahead_behind_plain": {k: [int((g > 1e-9).sum()), int((g < -1e-9).sum())]
                                   for k, g in gap.items()},
            "misheard_most_more": sorted(
                ((round(float(g), 3), r["seed"]) for g, r in zip(gap["misheard"], mine,
                                                                 strict=True)), reverse=True)[:5],
        }  # fmt: skip
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    rows = {x: [r for b in ("a", "b") for r in read(a.results / f"exp11_{x}_{b}")] for x in PLANS}
    text = json.dumps({x: spread(r) for x, r in rows.items()}, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
