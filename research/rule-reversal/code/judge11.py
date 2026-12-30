"""The pass lines of notes/exp11_plan_20261231.md, applied to the raw rows.

python research/rule-reversal/code/judge11.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import judge2
import numpy as np
from exp10 import SEEN
from exp11 import PLANS, STUCK, leads, quantities
from judge2 import HERE, Table, table
from judge4 import joined
from look3 import read
from look10 import fails
from run import boot

judge2.quantities = quantities  # type: ignore[assignment]
WHEN = (*map(str, SEEN), "end")
SHOWN = ("stuck", "fails", "right", *(f"{k}_{v}" for k in ("new", "old_kept", "others")
         for v in WHEN), "stands", "misheard", "alive", "quiet", "max_hz")  # fmt: skip


def told(rows: list[dict[str, Any]]) -> list[float]:
    """How well does the field without born units tell which rests will be stuck? Chance that a
    rest that is not stuck has the greater lead (even = 0.5), wirings drawn again."""
    bad = np.array([fails(r)[0].sum(0) >= STUCK for r in rows])
    lead = np.array([leads(r) for r in rows])

    def area(at: Any) -> float:
        yes, no = lead[at][bad[at]], lead[at][~bad[at]]
        if not len(yes) or not len(no):
            return 0.5
        return float(np.mean([(no > x).mean() + 0.5 * (no == x).mean() for x in yes]))

    rng = np.random.default_rng(0)
    again = [area(rng.integers(len(rows), size=len(rows))) for _ in range(2000)]
    lo, hi = np.percentile(again, [2.5, 97.5])
    return [round(float(x), 4) for x in (area(np.arange(len(rows))), lo, hi)]


def lines(t: dict[str, Table], area: list[float]) -> dict[str, bool]:
    calm, odd = t["calm"], t["odd"]
    n = {k: boot(calm["hush"][k]) for k in SHOWN}

    def gap(world: Table, k: str, other: str) -> list[float]:
        return boot(world["hush"][k] - world[other][k])

    return {
        "M1_the_field_tells_which": area[1] > 0.5 and area[0] >= 0.65,
        "M2_fewer_stuck": gap(calm, "stuck", "plain")[2] < 0,
        "M3_right_more_often": gap(calm, "right", "plain")[1] > 0,
        "M4_nothing_lost": n["new_16"][0] >= 0.70
        and min(n["old_kept_16"][0], n["old_kept_end"][0]) >= 0.75
        and gap(calm, "new_16", "plain")[1] > -0.10,
        "M5_better_than_by_lot": gap(calm, "stuck", "lot")[2] < 0,
        "M6_better_than_louder": gap(calm, "stuck", "push")[2] < 0,
        "M7_with_exceptions_too": gap(odd, "stuck", "plain")[2] < 0
        and gap(odd, "right", "plain")[1] > 0,
        "M8_heard_as_well": gap(calm, "misheard", "plain")[2] < 0.05,
    }


def numbers(t: dict[str, Table]) -> dict[str, object]:
    n: dict[str, object] = {}
    for part, arms in t.items():
        for arm, q in arms.items():
            n.update({f"{part}_{arm}_{k}": boot(q[k]) for k in SHOWN})
            if arm != "hush":
                n.update({f"{part}_{k}_hush-{arm}": boot(arms["hush"][k] - q[k]) for k in SHOWN})
            if arm not in ("plain", "hush"):
                n.update({f"{part}_{k}_{arm}-plain": boot(q[k] - arms["plain"][k]) for k in SHOWN})
    return {**n, "wirings": len(t["calm"]["hush"]["right"])}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    sets = {b: {x: table(a.results / f"exp11_{x}_{b}") for x in PLANS} for b in ("a", "b")}
    sets["both"] = {x: joined(sets["a"][x], sets["b"][x]) for x in PLANS}
    rows = {b: [r for r in read(a.results / f"exp11_calm_{b}") if r["arm"] == "plain"]
            for b in ("a", "b")}  # fmt: skip
    rows["both"] = rows["a"] + rows["b"]
    areas = {b: told(r) for b, r in rows.items()}
    blocks = {b: lines(t, areas[b]) for b, t in sets.items()}
    final = blocks["both"]  # all lines are judged on both sets of wirings together
    got = {
        "repaired": all(v for k, v in final.items() if k[:2] in ("M2", "M3", "M4")),
        "final": final,
        "blocks": blocks,
        "field_tells": areas,
        "numbers": {b: numbers(t) for b, t in sets.items()},
    }
    text = json.dumps(got, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
