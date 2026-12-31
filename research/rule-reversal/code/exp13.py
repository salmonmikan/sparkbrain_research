"""Experiment 13: a scene changes to rests that nothing ever had before, and later back. Units that
quiet all sorts of places were born and settled long before: do they keep a new rest from being
learned?

    python research/rule-reversal/code/exp13.py --out OUT --part fresh --seeds 7800 7832
    python research/rule-reversal/code/exp13.py --out OUT --check      # recompute from raw

The four scenes of ``alike`` (experiment 5) without exceptions. After 160 visits every cue of
scene 0 has a third rest, drawn from all sixteen places; after 32 visits to it, the first again.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from exp3 import Plan, live
from exp5 import reading
from exp11 import STUCK
from exp12 import ARMS, Watched
from look10 import fails
from run import TRIES, main

STAYS, BACK = 32, 16  # visits to scene 0 with the new rests, and then with the first ones
NEW, OLD = (4, 8, 16, 32), (4, 16)
AFTER = (0, *NEW, *(STAYS + n for n in OLD))
PLANS = {
    "fresh": Plan(480, 0, 2, (), tuple(ARMS), scenes=4, drawn=4, alike=True, turns=160,
                  after=AFTER, flip=STAYS, flips=2, fresh=True),
}  # fmt: skip


def job(args: tuple[int, tuple[str, ...], str, int | None]) -> list[dict[str, Any]]:
    seed, arms, part, topology = args
    where, rows = seed if topology is None else topology, []
    for a in arms:
        row = live(seed, a, PLANS[part], where, ARMS, Watched)
        rows.append(
            {"seed": seed, "arm": a, **row, "quiet": Watched.last.piled[:: len(row["scenes"])]}
        )
    return rows


def quantities(row: dict[str, Any]) -> dict[str, float]:
    """new_4 = four visits to scene 0 after it got rests that nothing had before, before any cue
    came: how often does the new rest come first, of the three that the cue has had by then (even
    = 1/3)? back_4 = four visits after it got its first rests again: how often do those come
    first? before = the first rests, before the change. others = in the other three scenes, after
    the change; others_end = at the end. fails, stuck = as in exp12.py. born_new = of the three
    new rests, how many got a unit born for them. quiet_before = places a living unit quiets just
    before the change."""
    pairs = [(tuple(c), tuple(r)) for c, r in row["pairs"]]
    n = len(row["scenes"])

    def first(t: int, scene: int, rule: int) -> float:
        return reading(np.array(row["tests"][t]["hits"][scene], float) / TRIES, pairs, rule)[0]

    q = {"before": first(0, 0, 0)}
    q |= {f"new_{v}": first(1 + k, 0, n) for k, v in enumerate(NEW)}
    q |= {f"back_{v}": first(1 + len(NEW) + k, 0, 0) for k, v in enumerate(OLD)}
    tests = range(1, len(row["tests"]))
    q["others"] = float(np.mean([first(t, s, s) for t in tests for s in range(1, n)]))
    q["others_end"] = float(np.mean([first(tests[-1], s, s) for s in range(1, n)]))
    fail = fails(row)[0]  # against all three rests a cue has had
    q["fails"] = float(fail.mean())
    q["stuck"] = float((fail.mean(0) >= STUCK / 5).mean())
    stood = np.array(row["stood"]).reshape(len(row["where"]), -1)
    q["misheard"] = float((stood.min(1) < 1).mean())
    q["born_new"] = float(len({b[1] for b in row["births"] if b[1] in ("N0", "N1", "N2")}))
    q["quiet_before"] = float(np.mean(row["quiet"][0] or [0]))
    q["quiet_end"] = float(np.mean(row["quiet"][-1] or [0]))
    q["alive"] = float(row["tests"][-1]["alive"])
    q["hz"], q["max_hz"] = float(np.mean(row["hz"])), max(row["hz"])
    return q


if __name__ == "__main__":
    main(__doc__, ARMS, PLANS, job, quantities, "exp13")
