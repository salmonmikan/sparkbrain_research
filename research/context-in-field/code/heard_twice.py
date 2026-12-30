"""Experiment 3: experiment 2 again, with ears that must be heard twice.

In experiment 2 an ear that fires by mistake (to a cue, a rest, or the field's own firing) turns
the scene at once. Here (``twice``) the ear feeds a nod, a unit that fires only when the ear
fires again 100 to 450 ms after an earlier spike, and the nod turns the scene. Nothing outside
the field is asked. (Not called exp3.py: that name is rule-reversal's, and is imported here.)
"""

from __future__ import annotations

from typing import Any

import exp1
import exp2
from exp2 import Lone, Theirs, Told, live, replace
from ring import Shape

ARMS = {
    "ring": exp1.Arm(),
    "twice": exp1.Arm(Shape(twice=True)),
    "ring_told": exp1.Arm(Told()),  # a ceiling: the program says which scene
    "table": exp2.ARMS["table"],
}
PLANS = {"alike": replace(exp2.PLANS["alike"], arms=tuple(ARMS))}


def job(args: tuple[int, tuple[str, ...], str]) -> list[dict[str, Any]]:
    seed, arms, part = args
    rows = []
    for a in arms:
        arm = ARMS[a]
        way = arm.table or arm.shape
        kind = exp2.Doubt if arm.table else Lone
        rows.append({"doubts": [], "picked": [], "seed": seed, "arm": a,
                     **live(seed, a, PLANS[part], seed, {a: Theirs(way)}, kind)})  # fmt: skip
    return rows


if __name__ == "__main__":
    exp1.main(__doc__, ARMS, PLANS, job, exp2.quantities, "heard_twice", (7400, 7424))
