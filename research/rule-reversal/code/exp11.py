"""Experiment 11: one continuation in ten fails nearly every time. The field itself calls up the
wrong places there. Does it help if a born unit learns what to keep quiet?

    python research/rule-reversal/code/exp11.py --out OUT --part calm --seeds 7400 7432
    python research/rule-reversal/code/exp11.py --out OUT --check      # recompute from raw

The two worlds of experiment 10, without doubting the scene (``plain`` there and here).
"""

from __future__ import annotations

import ctypes as ct
from dataclasses import replace
from typing import Any

import numpy as np
from exp3 import Arm, live
from exp7 import BASE as BEFORE
from exp10 import PLANS as SAME
from exp10 import quantities as numbers
from hush import Hush, Hushing, quieted
from look10 import fails
from run import TRIES, main
from turn import CURRENT, GAP, OWN

BASE = Hushing(**{k: getattr(BEFORE, k) for k in BEFORE.__dataclass_fields__})
HUSH = 6.0
ARMS = {
    "plain": Arm(BASE),
    "hush": Arm(replace(BASE, hush=HUSH)),  # quiets the places that came and were not the rest
    "lot": Arm(replace(BASE, hush=HUSH, whom="lot")),  # as many places, drawn by lot
    "push": Arm(replace(BASE, birth=replace(OWN, push=2 * OWN.push))),  # calls its rest louder
}
PLANS = {
    "calm": replace(SAME["calm"], arms=tuple(ARMS)),
    "odd": replace(SAME["odd"], arms=("plain", "hush")),
}
STUCK = 4  # of the 5 readings


class Kept(Hush):
    """Leaves the last life where ``job`` finds it."""

    last: Hush

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        Kept.last = self


def bare(life: Hush, cues: list[Any], seed: int) -> np.ndarray:
    """What the field calls up with every born unit silent. (cue, place, 0 = by the time the rest
    is due / 1 = after), spikes in 2 x TRIES tries."""
    out = np.zeros((len(cues), 16, 2), int)
    for k in range(2 * TRIES):
        noise = np.random.SeedSequence([seed, 11, k]).generate_state(2).tolist()
        twin = life.g.frozen(noise[0], 220)
        for unit in (*life.at, *life.marks):
            twin.lib.sim_retune(twin.ptr, int(unit), ct.c_double(1e6), ct.c_double(4.0),
                                ct.c_double(1.0))  # fmt: skip
        twin.run(200)
        for i, cue in enumerate(cues):
            one = twin.frozen(noise[1], 40)
            one.inject([(0, r, CURRENT) for r in cue])
            one.run(GAP - 6)
            for part, ms in enumerate((9, 7)):
                _, u, _ = one.run(ms)
                out[i, :, part] += [(u == x).sum() for x in one.receptors]
    return out


def job(args: tuple[int, tuple[str, ...], str, int | None]) -> list[dict[str, Any]]:
    seed, arms, part, topology = args
    where, rows = seed if topology is None else topology, []
    for a in arms:
        row = live(seed, a, PLANS[part], where, ARMS, Kept)
        life = Kept.last
        cues = [p[0] for p in row["pairs"][:3]]
        rows.append({"seed": seed, "arm": a, **row, "quiet": quieted(life),
                     "bare": bare(life, cues, seed).tolist()})  # fmt: skip
    return rows


def leads(row: dict[str, Any]) -> np.ndarray:
    """(scene 1-3, cue): with every born unit silent, how much more does the field call up the
    rest of this scene than the other rest of the cue? As ``first`` in exp5.py: each rest less how
    much it comes after the cues that never have it."""
    pairs = [(tuple(c), tuple(r)) for c, r in row["pairs"]]
    n = len(pairs) // 3
    has = [[pairs[3 * s + i][1] for s in range(n)] for i in range(3)]
    early = np.array(row["bare"], float)[:, :, 0] / (2 * TRIES)

    def gain(i: int, rest: tuple[int, ...]) -> float:
        other = [early[j, list(rest)].mean() for j in range(3) if rest not in has[j]]
        return float(early[i, list(rest)].mean() - np.mean(other))

    return np.array([[gain(i, has[i][s]) - max(gain(i, r) for r in set(has[i]) - {has[i][s]})
                      for i in range(3)] for s in range(1, n)])  # fmt: skip


def quantities(row: dict[str, Any]) -> dict[str, float]:
    """As in exp10.py. fails = of the 9 rests in the scenes whose rule never changes, over the 5
    readings: how often does the other rest of the cue come as much or more? stuck = share of
    these rests that fail in at least 4 of the 5. quiet = places a living unit quiets."""
    fail = fails(row)[0]
    return {
        **numbers(row),
        "fails": float(fail.mean()),
        "stuck": float((fail.sum(0) >= STUCK).mean()),
        "quiet": float(np.mean(row["quiet"] or [0])),
    }


if __name__ == "__main__":
    main(__doc__, ARMS, PLANS, job, quantities, "exp11")
