"""Experiment 9: the rule of a scene changes while we are away from it. Is that noticed on return?

    python research/rule-reversal/code/exp9.py --out OUT --part away --seeds 7000 7024
    python research/rule-reversal/code/exp9.py --out OUT --check      # recompute from raw

The four scenes of ``alike`` (experiment 5), 240 visits. ``away``: scene 0 is not visited for 80
visits, about 12 minutes; when it is again every cue has its other rest there, for good.
``here``: the same, but scene 0 keeps coming with its old rule until then.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import numpy as np
from exp3 import AWAY, Plan, live
from exp5 import reading
from exp7 import ARMS
from run import TRIES, main
from voice import Voice

SEEN = (0, 1, 2, 4, 8)  # visits to scene 0 since its rule changed
HERE = Plan(400, 0, 2, (), ("plain", "weigh", "voice"), scenes=4, drawn=4, alike=True,
            turns=240 + AWAY, after=SEEN)  # fmt: skip
PLANS = {"away": replace(HERE, gone=AWAY), "here": replace(HERE, arms=("plain", "voice"))}


def job(args: tuple[int, tuple[str, ...], str, int | None]) -> list[dict[str, Any]]:
    seed, arms, part, topology = args
    where = seed if topology is None else topology
    return [{"seed": seed, "arm": a, **live(seed, a, PLANS[part], where, ARMS, Voice)}
            for a in arms]  # fmt: skip


def quantities(row: dict[str, Any]) -> dict[str, float]:
    """new_4 = after four visits to scene 0 since its rule changed, before any cue came: how often
    does the new rest of a cue come first, not the old one? (even = 0.5) old_kept_ = is the old
    rest still remembered after its cue, whenever it comes? others_ = in the other three scenes,
    how often their own rest comes first. end = after 80 visits, about 20 of them to scene 0.
    misheard = share of visits in which the wrong scene stood at one cue or more; back_wrong = the
    same in the first four visits to scene 0 since."""
    pairs = [(tuple(c), tuple(r)) for c, r in row["pairs"]]
    q: dict[str, float] = {}
    for name, t in zip((*map(str, SEEN), "end"), row["tests"], strict=True):
        got = [reading(np.array(h, float) / TRIES, pairs, s) for s, h in enumerate(t["hits"])]
        q[f"new_{name}"] = 1 - got[0][1]
        q[f"old_kept_{name}"] = float(np.mean([g[2][0] for g in got]))
        q[f"others_{name}"] = float(np.mean([g[1] for g in got[1:]]))
    where = np.array(row["where"])
    wrong = np.array(row["stood"]).reshape(len(where), -1).min(1) < 1
    since = np.flatnonzero(where == 0)
    q["misheard"] = float(wrong.mean())
    q["back_wrong"] = float(wrong[since[since >= HERE.turns][:4]].mean())
    q["doubted"] = float(len(row["doubts"]))
    q["alive"] = float(row["tests"][-1]["alive"])
    q["hz"], q["max_hz"] = float(np.mean(row["hz"])), max(row["hz"])
    return q


if __name__ == "__main__":
    main(__doc__, ARMS, PLANS, job, quantities, "exp9")
