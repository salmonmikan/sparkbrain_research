"""Counted after the fact for notes/exp8_20261230.md: in how many wirings is a real change taken in
when exceptions come too? How often does another scene stand? What do exceptions cost each arm?

python research/rule-reversal/code/look8.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
from exp8 import PLANS, quantities
from judge2 import HERE
from look3 import read
from look6 import given_up
from look7 import by_mishearing, taken_in
from run import boot


def cost(calm: list[dict[str, Any]], odd: list[dict[str, Any]]) -> dict[str, Any]:
    """The same wirings with and without exceptions: what is lost, per arm."""
    a, b = ({(r["arm"], r["seed"]): quantities(r) for r in rows} for rows in (calm, odd))
    out: dict[str, Any] = {}
    for arm in dict.fromkeys(x for x, _ in a):
        seeds = [s for x, s in a if x == arm]
        out[arm] = {k: boot(np.array([b[arm, s][k] - a[arm, s][k] for s in seeds]))
                    for k in ("mixed_first", "back_first", "wrong_at", "doubted")
                    if k in a[arm, seeds[0]]}  # fmt: skip
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    rows = {x: [r for b in ("a", "b") for r in read(a.results / f"exp8_{x}_{b}")] for x in PLANS}
    got = {
        "taken_in": {x: taken_in(r) for x, r in rows.items() if x.startswith("changed")},
        "cost": cost(rows["alike0"], rows["alike20"]),
        "given_up": {x: {k: v for k, v in given_up(r).items() if k in PLANS[x].arms}
                     for x, r in rows.items() if x.startswith("alike")},
        "by_mishearing": {x: by_mishearing(r) for x, r in rows.items() if x.startswith("alike")},
    }  # fmt: skip
    text = json.dumps(got, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
