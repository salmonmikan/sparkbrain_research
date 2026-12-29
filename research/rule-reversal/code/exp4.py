"""Experiment 4: does doubting the scene keep the rule of the scene that is away?

    python research/rule-reversal/code/exp4.py --out OUT --part back --seeds 3800 3824
    python research/rule-reversal/code/exp4.py --out OUT --check      # recompute from raw

Lives and readings are those of experiment 3. ``changed``: halfway, each scene gets the rests of
the other for good, so that doubting the scene is the wrong thing to do.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import numpy as np
from doubt import Doubt, Doubting
from exp3 import Arm, Plan, live
from exp3 import quantities as before
from run import main

WAY = Doubting(hold="late", each=0.3, ends=(-1.0, 2.0), scenes=True)
ARMS = {
    "plain": Arm(WAY),  # experiment 3's ``older``
    "doubt": Arm(replace(WAY, patience=2, gives_in=16)),
    "never": Arm(replace(WAY, patience=2)),  # never takes the rule of a scene for changed
    "told": Arm(replace(WAY, told=True)),
}
PLANS = {
    "back": Plan(240, 80, 2, (80, 81, 160, 161), ("plain", "doubt", "told")),
    "mixed": Plan(160, 0, 2, (16, 80), ("plain", "doubt"), more=(1000,)),
    "changed": Plan(160, 0, 2, (80, 84, 88, 96, 112), ("plain", "doubt", "never"), more=(1000,),
                    swap=80),
}  # fmt: skip


def job(args: tuple[int, tuple[str, ...], str, int | None]) -> list[dict[str, Any]]:
    seed, arms, part, topology = args
    where = seed if topology is None else topology
    return [{"seed": seed, "arm": a, **live(seed, a, PLANS[part], where, ARMS, Doubt)}
            for a in arms]  # fmt: skip


def quantities(row: dict[str, Any]) -> dict[str, float]:
    """Those of experiment 3, and: back = a scene that was away for 80 visits is back, before any
    cue came in it: is its rest first (both scenes, one after the other)? back_least = in the
    worse of the two; back_does = is that better than even. misheard = visits in which the wrong
    scene stood at one cue or more; late_right = in those, how often the right one stands from
    the third cue on; doubted = how often a scene was doubted."""
    q = before(row)
    stood = np.array(row["stood"]).reshape(len(row["where"]), -1)
    wrong = stood.min(1) < 1
    if "first0_160" in q:
        q["back"] = (q["first0_160"] + q["first1_end"]) / 2
        q["back_least"] = min(q["first0_160"], q["first1_end"])
        q["back_does"] = float(q["back_least"] > 0.5)
        q["back_right"] = (q["right_160"] + q["right_end"]) / 2
        q["away_misheard"] = float(wrong[80:].sum())
    q["misheard"] = float(wrong.sum())
    q["late_right"] = float(stood[wrong][:, 2:].mean()) if wrong.any() else 1.0
    q["doubted"] = float(len(row["doubts"]))
    return q


if __name__ == "__main__":
    main(__doc__, ARMS, PLANS, job, quantities, "exp4")
