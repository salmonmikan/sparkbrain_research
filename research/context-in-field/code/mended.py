"""Experiment 12: the slip in experiment 10's field is mended. Is a scene found and kept now, and
does it help if a seat that is nobody's scene is given back?

    python research/context-in-field/code/mended.py --out OUT --seeds 9200 9224
    python research/context-in-field/code/mended.py --out OUT --check      # recompute from raw

In experiment 10 a ``sure`` that was going could be started again while it went on: it then had
several beats, and counted for several among the three it takes to fill a seat. ``mended`` has
the one change that it can't (``once``). ``give`` is mended, and its seats can be lost: a link
from every doubt to a unit ``leave`` grows when what comes under its ring is not what its seat
says, and shrinks when it is; when a doubt makes ``leave`` fire, the seat is open again.
``*_slip``: the same in the world of experiment 11, where at one cue in ten the other rest comes.
"""

from __future__ import annotations

from typing import Any

import exp1
import unsaid
from clue import Clues
from slips import Plan
from slips import quantities as counted
from unsaid import Unsaid

MENDED = Unsaid(once=True)
GIVE = Unsaid(once=True, wear=0.05)
ARMS = {
    "give": exp1.Arm(GIVE),
    "mended": exp1.Arm(MENDED),
    "found": exp1.Arm(Unsaid()),  # as it ran in experiment 10
    "blind": exp1.Arm(Clues(clue=False)),
    "give_slip": exp1.Arm(GIVE),
    "mended_slip": exp1.Arm(MENDED),
}
PLANS = {"mended": Plan(320, 80, tuple(ARMS))}


def job(args: tuple[int, tuple[str, ...], str]) -> list[dict[str, Any]]:
    seed, arms, part = args
    plan = PLANS[part]
    return [{"seed": seed, "arm": a, "slip": (slip := plan.slip if a.endswith("_slip") else 0.0),
             **unsaid.live(seed, a, plan, ARMS[a], slip)} for a in arms]  # fmt: skip


def quantities(row: dict[str, Any]) -> dict[str, float]:
    """Those of experiment 11; lost: is the scene lost in this wiring (stay_5 under 0.9)?
    gone: how many seats were given back."""
    q = counted(row)
    q["lost"] = float(q["stay_5"] < 0.9)
    if "gone" in row:
        q["gone"] = float(len(row["gone"]))
    return q


if __name__ == "__main__":
    exp1.main(__doc__, ARMS, PLANS, job, quantities, "mended", (9200, 9224))
