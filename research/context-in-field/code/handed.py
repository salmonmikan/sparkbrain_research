"""Experiment 5: experiment 4 again, but no ear and no ring is made for a scene (pool.py).

Eight ears, all open to every touch, are there from the start. Which of them comes to stand for
which scene, and how many are used, is left to what is touched again and again.
"""

from __future__ import annotations

from typing import Any

import exp1
import exp2
import numpy as np
import uneven
from exp2 import Theirs, Told, live, replace
from pool import Pool, Pooled
from uneven import Late, LateLone, LateTable

ARMS = {
    "pool": exp1.Arm(Pool()),
    "pool_fixed": exp1.Arm(Pool(step=0.0)),  # the same, but experience changes no ear
    "doors": uneven.ARMS["doors"],  # experiment 4: an ear and a ring made for every scene
    "ring_told": exp1.Arm(Told()),
    "table_told": exp2.ARMS["table_told"],
}
PLANS = {"alike": replace(exp2.PLANS["alike"], arms=tuple(ARMS))}


class LatePool(Late, Pooled):
    pass


def heard_by(life: Any, scenes: Any) -> list[int]:
    """As in uneven.py; an ear that stands for no scene (or not quite for one) counts as none."""
    of = [set(life.row[list(s)].tolist()) for s in scenes]
    ring = {r: next((k for k, s in enumerate(of) if s == set(life.ears[e].source.tolist())), -1)
            for r, e in life.ear_of.items()}  # fmt: skip
    mine = [[ring[u] for u in s.source.tolist() if u in ring] for s in life.sparks]
    return [m[0] if len(m) == 1 else -1 for m in mine]


def job(args: tuple[int, tuple[str, ...], str]) -> list[dict[str, Any]]:
    seed, arms, part = args
    rows = []
    for a in arms:
        arm, made = ARMS[a], []
        way = arm.table or arm.shape
        cls = LateTable if arm.table else LatePool if isinstance(way, Pool) else LateLone

        def kind(*given: Any, cls: Any = cls, made: list[Any] = made) -> Any:
            made.append(cls(*given))
            return made[-1]

        row = live(seed, a, PLANS[part], seed, {a: Theirs(way)}, kind)
        rows.append({"doubts": [], "picked": [], "seed": seed, "arm": a, **row})
        if not arm.table:
            rows[-1]["heard_by"] = heard_by(made[0], row["scenes"])
        if isinstance(way, Pool):
            life = made[0]
            place = {int(u): p for p, u in enumerate(life.row)}
            rows[-1]["ears"] = [sorted(place[u] for u in e.source.tolist())
                                for e in life.ears.values()]  # fmt: skip
            order = list(life.ears)
            rows[-1]["learned"] = [[round(t), order.index(e), on] for t, e, on in life.learned]
    return rows


def settled(row: dict[str, Any]) -> float:
    """In the second half of the life: of the times a scene was heard, the share that went to the
    ear that hears it most, over the four scenes; 0 if two scenes share that ear."""
    half = [(e, tuple(on)) for t, e, on in row["learned"] if t > row["learned"][-1][0] / 2]
    top, shares = [], []
    for s in row["scenes"]:
        mine = [e for e, on in half if on == tuple(sorted(s))]
        if not mine:
            return 0.0
        top.append(max(set(mine), key=mine.count))
        shares.append(mine.count(top[-1]) / len(mine))
    return float(np.mean(shares)) if len(set(top)) == len(top) else 0.0


def quantities(row: dict[str, Any]) -> dict[str, float]:
    """Those of experiment 4; for the pools also ``settled``; ``one_each``: of the four scenes, the
    share that exactly one ear stands for at the end; ``taken``: how many ears stand for a scene."""
    q = uneven.quantities(row)
    if "ears" in row:
        ears = [tuple(e) for e in row["ears"]]
        q["settled"] = settled(row) if row["learned"] else 0.0
        q["one_each"] = sum(ears.count(tuple(sorted(s))) == 1 for s in row["scenes"]) / 4
        q["taken"] = float(sum(len(e) > 0 for e in ears))
    return q


if __name__ == "__main__":
    exp1.main(__doc__, ARMS, PLANS, job, quantities, "handed", (7800, 7824))
