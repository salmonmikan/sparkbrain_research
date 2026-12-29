"""Experiment 6: every hit and miss of a visit counts. Is a misheard scene noticed sooner?

    python research/rule-reversal/code/exp6.py --out OUT --part alike --seeds 4200 4232
    python research/rule-reversal/code/exp6.py --out OUT --check      # recompute from raw

``alike`` is that of experiment 5 (four scenes, any two agree on one of three cues). ``changed``
is that of experiment 4: halfway, two scenes swap their rests for good.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import numpy as np
from exp3 import Arm, live
from exp4 import PLANS as CHANGED
from exp4 import WAY
from exp4 import quantities as swapped
from exp5 import PLANS as BEFORE
from exp5 import quantities as numbers
from run import TRIES, main
from weigh import Weigh, Weighing

BASE = Weighing(**{k: getattr(WAY, k) for k in WAY.__dataclass_fields__})
ARMS = {
    "plain": Arm(BASE),
    "doubt": Arm(replace(BASE, patience=2, gives_in=16)),
    "weigh": Arm(replace(BASE, trust=1.0, gives_in=16)),
    "weigh3": Arm(replace(BASE, trust=3.0, gives_in=16)),
    "told": Arm(replace(BASE, told=True)),
    # what is written is always right, as in ``told``, but in a reading the scene has to be heard
    "listens": Arm(replace(BASE, told=True, listens=True)),
}
PLANS = {
    "alike": replace(BEFORE["alike"], arms=("plain", "doubt", "weigh", "told", "listens")),
    "changed": replace(CHANGED["changed"], arms=("plain", "doubt", "weigh")),
}


def job(args: tuple[int, tuple[str, ...], str, int | None]) -> list[dict[str, Any]]:
    seed, arms, part, topology = args
    where = seed if topology is None else topology
    return [{"seed": seed, "arm": a, **live(seed, a, PLANS[part], where, ARMS, Weigh)}
            for a in arms]  # fmt: skip


def quantities(row: dict[str, Any]) -> dict[str, float]:
    """As in experiment 5, and per cue of a visit that began in the wrong scene: how often does
    the right one stand by then (cue2 ... cue6; before the first cue nothing can be known)?
    back_heard = how often the scene touched stands in the readings after 80 visits without it."""
    q = numbers(row) if len(row["scenes"]) > 2 else swapped(row)
    stood = np.array(row["stood"]).reshape(len(row["where"]), -1)
    wrong = stood[stood[:, 0] < 1]
    for k in range(1, stood.shape[1]):
        q[f"cue{k + 1}"] = float(wrong[:, k].mean()) if len(wrong) else 1.0
    q["began_wrong"] = float(len(wrong))
    q["wrong_at"] = 1.0 - float(stood.mean())
    if len(row["scenes"]) > 2:
        q["back_heard"] = (row["tests"][1]["right"][0] + row["tests"][2]["right"][1]) / 2 / TRIES
    return q


if __name__ == "__main__":
    main(__doc__, ARMS, PLANS, job, quantities, "exp6")
