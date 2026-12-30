"""Experiment 7: a scene heard clearly is where we are. Is a real change taken in sooner?

    python research/rule-reversal/code/exp7.py --out OUT --part alike --seeds 6000 6032
    python research/rule-reversal/code/exp7.py --out OUT --check      # recompute from raw

``alike`` (four scenes, two of them away for 80 visits) and ``changed`` (halfway, two scenes swap
their rests for good) are those of experiment 6.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from exp3 import Arm, live
from exp6 import BASE as BEFORE
from exp6 import PLANS as SAME
from exp6 import quantities as numbers
from run import main
from voice import Voice, Voicing

BASE = Voicing(**{k: getattr(BEFORE, k) for k in BEFORE.__dataclass_fields__})
WEIGH = replace(BASE, trust=1.0, gives_in=16)
ARMS = {
    "plain": Arm(BASE),
    "doubt": Arm(replace(BASE, patience=2, gives_in=16)),
    "weigh": Arm(WEIGH),
    "soon": Arm(replace(WEIGH, gives_in=2)),  # two lost visits are enough, however it was heard
    "twice": Arm(replace(WEIGH, clear=8)),  # two are enough if it was heard clearly
    "voice": Arm(replace(WEIGH, clear=0)),  # heard clearly: not doubted at all
}
PLANS = {
    "alike": replace(SAME["alike"], arms=("plain", "doubt", "weigh", "soon", "voice")),
    "changed": replace(SAME["changed"], arms=tuple(ARMS)),
}


def job(args: tuple[int, tuple[str, ...], str, int | None]) -> list[dict[str, Any]]:
    seed, arms, part, topology = args
    where = seed if topology is None else topology
    return [{"seed": seed, "arm": a, **live(seed, a, PLANS[part], where, ARMS, Voice)}
            for a in arms]  # fmt: skip


def quantities(row: dict[str, Any]) -> dict[str, float]:
    """As in experiment 6. began_wrong is the number of visits that began in the wrong scene."""
    return numbers(row)


if __name__ == "__main__":
    main(__doc__, ARMS, PLANS, job, quantities, "exp7")
