"""Experiment 8: now and then the wrong rest comes. Is an exception taken for a change of rule?

    python research/rule-reversal/code/exp8.py --out OUT --part alike20 --seeds 6400 6424
    python research/rule-reversal/code/exp8.py --out OUT --check      # recompute from raw

``alike`` and ``changed`` of experiment 7, but a share of the cues (10 or 20 %: the number at the
end) is followed by a rest that this cue has in another scene.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from exp3 import live
from exp7 import ARMS, quantities
from exp7 import PLANS as BEFORE
from run import main
from voice import Voice

FOUR = ("plain", "doubt", "weigh", "voice")
PLANS = {
    **{f"alike{n}": replace(BEFORE["alike"], arms=FOUR, odd=n / 100) for n in (0, 20)},
    **{f"changed{n}": replace(BEFORE["changed"], arms=(*FOUR, "soon"), odd=n / 100)
       for n in (0, 10, 20)},
}  # fmt: skip


def job(args: tuple[int, tuple[str, ...], str, int | None]) -> list[dict[str, Any]]:
    seed, arms, part, topology = args
    where = seed if topology is None else topology
    return [{"seed": seed, "arm": a, **live(seed, a, PLANS[part], where, ARMS, Voice)}
            for a in arms]  # fmt: skip


if __name__ == "__main__":
    main(__doc__, ARMS, PLANS, job, quantities, "exp8")
