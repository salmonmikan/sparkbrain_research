"""Experiment 10: all at once. The rule of a scene changes while we are away from it, scenes are
misheard, and one cue in five is followed by an exception. Is the change still noticed on return?

    python research/rule-reversal/code/exp10.py --out OUT --part odd --seeds 7200 7232
    python research/rule-reversal/code/exp10.py --out OUT --check      # recompute from raw

The world ``away`` of experiment 9, read later too. ``odd``: every cue is followed by its other
rest with a chance of 20%; after the change that is, in scene 0, the old one. ``calm``: never.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import numpy as np
from exp3 import live
from exp5 import reading
from exp7 import ARMS
from exp9 import PLANS as BEFORE
from run import TRIES, main
from voice import Voice

SEEN = (0, 4, 8, 16)  # visits to scene 0 since its rule changed
CALM = replace(BEFORE["away"], visits=460, after=SEEN, arms=("plain", "voice"))
PLANS = {"odd": replace(CALM, odd=0.2), "calm": CALM}


def job(args: tuple[int, tuple[str, ...], str, int | None]) -> list[dict[str, Any]]:
    seed, arms, part, topology = args
    where = seed if topology is None else topology
    return [{"seed": seed, "arm": a, **live(seed, a, PLANS[part], where, ARMS, Voice)}
            for a in arms]  # fmt: skip


def quantities(row: dict[str, Any]) -> dict[str, float]:
    """As in exp9.py. end = after 140 visits, about 35 of them to scene 0.

    right = over all four scenes and the readings from 4 visits on, how often the rest that holds
    now comes first. stands = at the cues since the change, how often the scene that is there does.
    """
    pairs = [(tuple(c), tuple(r)) for c, r in row["pairs"]]
    q: dict[str, float] = {}
    for name, t in zip((*map(str, SEEN), "end"), row["tests"], strict=True):
        got = [reading(np.array(h, float) / TRIES, pairs, s) for s, h in enumerate(t["hits"])]
        q[f"new_{name}"] = 1 - got[0][1]
        q[f"old_kept_{name}"] = float(np.mean([g[2][0] for g in got]))
        q[f"others_{name}"] = float(np.mean([g[1] for g in got[1:]]))
    late = (*map(str, SEEN[1:]), "end")
    q["right"] = float(np.mean([(q[f"new_{n}"] + 3 * q[f"others_{n}"]) / 4 for n in late]))
    stood = np.array(row["stood"]).reshape(len(row["where"]), -1)
    wrong = stood.min(1) < 1
    q["stands"] = float(stood[CALM.turns :].mean())
    q["misheard"] = float(wrong.mean())
    q["doubted"] = float(len(row["doubts"]))
    q["alive"] = float(row["tests"][-1]["alive"])
    q["hz"], q["max_hz"] = float(np.mean(row["hz"])), max(row["hz"])
    return q


if __name__ == "__main__":
    main(__doc__, ARMS, PLANS, job, quantities, "exp10")
