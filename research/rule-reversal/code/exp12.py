"""Experiment 12: the rule of a scene changes again and again, there and back. What a born unit has
once quieted it never lets go: do the quiet places pile up and get in the way?

    python research/rule-reversal/code/exp12.py --out OUT --part flips --seeds 7600 7632
    python research/rule-reversal/code/exp12.py --out OUT --check      # recompute from raw

The four scenes of ``alike`` (experiment 5) without exceptions. After 160 visits scene 0 has the
other rest of every cue; after every 16 visits to it, it changes back or forth, six times in all.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import numpy as np
from exp3 import Plan, live
from exp5 import reading
from exp11 import ARMS as BEFORE
from exp11 import STUCK, Kept
from hush import quieted
from look10 import fails
from run import TRIES, main

EVERY, FLIPS = 16, 6
AFTER = tuple(sorted({EVERY * k + n for k in range(FLIPS) for n in (0, 4)} | {EVERY * FLIPS}))
ARMS = {
    **{a: BEFORE[a] for a in ("plain", "hush")},
    # quiets every place but its cue and its rest as soon as it was right once
    "all": replace(BEFORE["hush"], way=replace(BEFORE["hush"].way, whom="all")),
}
PLANS = {
    "flips": Plan(680, 0, 2, (), tuple(ARMS), scenes=4, drawn=4, alike=True, turns=160,
                  after=AFTER, flip=EVERY, flips=FLIPS),
}  # fmt: skip


class Watched(Kept):
    """Also writes down how many places its born units quiet, each time it is asked."""

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        self.piled: list[list[int]] = []

    def ask(self, *args: Any, **more: Any) -> Any:
        self.piled.append(quieted(self))
        return super().ask(*args, **more)


def job(args: tuple[int, tuple[str, ...], str, int | None]) -> list[dict[str, Any]]:
    seed, arms, part, topology = args
    where, rows = seed if topology is None else topology, []
    for a in arms:
        row = live(seed, a, PLANS[part], where, ARMS, Watched)
        seen = Watched.last.piled[:: PLANS[part].scenes]  # a reading asks once per scene
        rows.append({"seed": seed, "arm": a, **row, "quiet": seen})
    return rows


def quantities(row: dict[str, Any]) -> dict[str, float]:
    """now_4_k = four visits to scene 0 after its k-th change, before any cue came: how often does
    the rest that holds now come first, not the other (even = 0.5)? now_16_k = the same just
    before the next change. now_4, now_16 = over all changes; early_, late_ = over the first, the
    last two. others = in the other three scenes, after the first change; others_end = at the end.
    fails = as in exp11.py. stuck = rests of these scenes that fail in at least 4 of 5 readings.
    quiet_first, quiet_mid, quiet_end = places a living unit quiets, just before the second
    change, before the fourth and at the end; piles = the end less the middle. grows = units alive
    at the end less those alive before the first change."""
    pairs = [(tuple(c), tuple(r)) for c, r in row["pairs"]]
    got = [[reading(np.array(h, float) / TRIES, pairs, s)[1] for s, h in enumerate(t["hits"])]
           for t in row["tests"]]  # fmt: skip
    q = {"before": got[0][0]}
    for k in range(FLIPS):
        for name, g in (("4", got[2 * k + 1]), ("16", got[2 * k + 2])):
            q[f"now_{name}_{k + 1}"] = g[0] if k % 2 else 1 - g[0]
    for name in ("4", "16"):
        each = [q[f"now_{name}_{k + 1}"] for k in range(FLIPS)]
        q[f"now_{name}"] = float(np.mean(each))
        q[f"early_{name}"], q[f"late_{name}"] = float(np.mean(each[:2])), float(np.mean(each[-2:]))
    q["others"] = float(np.mean([g[1:] for g in got[1:]]))
    q["others_end"] = float(np.mean(got[-1][1:]))
    fail = fails(row)[0]
    q["fails"] = float(fail.mean())
    q["stuck"] = float((fail.mean(0) >= STUCK / 5).mean())
    stood = np.array(row["stood"]).reshape(len(row["where"]), -1)
    q["misheard"] = float((stood.min(1) < 1).mean())
    for name, at in (("first", 2), ("mid", 6), ("end", -1)):
        q[f"quiet_{name}"] = float(np.mean(row["quiet"][at] or [0]))
    q["piles"] = q["quiet_end"] - q["quiet_mid"]
    q["alive"] = float(row["tests"][-1]["alive"])
    q["grows"] = q["alive"] - row["tests"][0]["alive"]
    q["hz"], q["max_hz"] = float(np.mean(row["hz"])), max(row["hz"])
    return q


if __name__ == "__main__":
    main(__doc__, ARMS, PLANS, job, quantities, "exp12")
