"""Experiment 5: four scenes instead of two. Does doubting still find the scene that is there?

    python research/rule-reversal/code/exp5.py --out OUT --part four --seeds 4000 4032
    python research/rule-reversal/code/exp5.py --out OUT --check      # recompute from raw

Visits as in experiment 4, but every cue has a rest of its own in each of four scenes (``four``).
60 visits to each, drawn anew every time; then scene 0 stays away for 80 visits, then scene 1.
``two`` is the same with the first two scenes only. ``alike``: four scenes, but a cue has only two
rests, and any two scenes agree on one of the three cues.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import numpy as np
from doubt import Doubt
from exp3 import Arm, Plan, live
from exp4 import WAY
from run import TRIES, main

DOUBT = replace(WAY, patience=2, gives_in=16)
ARMS = {
    "plain": Arm(WAY),
    "doubt": Arm(DOUBT),
    "guess": Arm(replace(DOUBT, guess=True)),  # doubts as often, but the new scene is drawn
    "told": Arm(replace(WAY, told=True)),
}
FOUR = ("plain", "doubt", "guess", "told")
PLANS = {
    "four": Plan(400, 0, 2, (240, 320), FOUR, learn=240, scenes=4, drawn=4),
    "alike": Plan(400, 0, 2, (240, 320), FOUR, learn=240, scenes=4, drawn=4, alike=True),
    "two": Plan(280, 0, 2, (120, 200), ("plain", "doubt", "told"), learn=120, drawn=4),
}


def job(args: tuple[int, tuple[str, ...], str, int | None]) -> list[dict[str, Any]]:
    seed, arms, part, topology = args
    where = seed if topology is None else topology
    return [{"seed": seed, "arm": a, **live(seed, a, PLANS[part], where, ARMS, Doubt)}
            for a in arms]  # fmt: skip


def wins(x: float) -> float:
    return 1.0 if x > 1e-9 else 0.5 if x > -1e-9 else 0.0


def reading(hits: np.ndarray, pairs: list[Any], here: int) -> tuple[float, float, list[float]]:
    """What the three cues call up after scene ``here``. first = share of cues whose rest of this
    scene comes most by the time it is due, among all the rests this cue has (even = 1 / rests);
    couple = the same against one other rest at a time (even = 0.5). kept = per scene: do the
    rests of that scene come more after their cue than after a cue that never has them, whenever
    they come? (even = 0.5)"""
    n = len(pairs) // 3
    has = [[tuple(pairs[3 * s + i][1]) for s in range(n)] for i in range(3)]
    early, ever = hits[:, :, 0], hits.sum(2)

    def came(h: np.ndarray, cue: int, rest: tuple[int, ...]) -> float:
        return float(h[cue, list(rest)].mean())

    first, couple, kept = [], [], [[] for _ in range(n)]
    for i, mine in enumerate(has):
        gain = {}
        for s, rest in enumerate(mine):
            not_its = [j for j in range(3) if rest not in has[j]]
            gain[rest] = came(early, i, rest) - np.mean([came(early, j, rest) for j in not_its])
            for j in not_its:  # how easily the cue and the place fire is taken out
                back = [r for r in has[j] if r not in mine]
                d = [came(ever, i, r) - came(ever, j, r) for r in back]
                kept[s].append(wins(came(ever, i, rest) - came(ever, j, rest) - np.mean(d)))
        best = [r for r, g in gain.items() if g > max(gain.values()) - 1e-9]
        first.append((mine[here] in best) / len(best))
        couple += [wins(gain[mine[here]] - g) for r, g in gain.items() if r != mine[here]]
    return float(np.mean(first)), float(np.mean(couple)), [float(np.mean(k)) for k in kept]


def turned(hits: np.ndarray, pairs: list[Any], here: int) -> float:
    """Share of cues for which scene ``here`` brings forward its own rest most: how much a rest
    comes in time after this scene, less how much it does after all scenes on average. Unlike
    ``first`` it does not suffer when the rests of a cue cover the same places, but it only says
    that the scene pulls the right way, not that its rest wins. hits: (scene, cue, place, part)"""
    n, got = len(hits), []
    for i in range(3):
        mine = [tuple(pairs[3 * s + i][1]) for s in range(n)]
        came = {r: hits[:, i, list(r), 0].mean(1) for r in mine}
        gain = {r: c[here] - c.mean() for r, c in came.items()}
        best = [r for r, g in gain.items() if g > max(gain.values()) - 1e-9]
        got.append((mine[here] in best) / len(best))
    return float(np.mean(got))


def quantities(row: dict[str, Any]) -> dict[str, float]:
    """mixed_ = while all scenes keep coming, back_ = after 80 visits without it a scene is touched
    again and no cue has come in it yet (scene 0, later scene 1; back0_, back1_ = one of them).
    first = how often is it the rest of this scene that comes first, out of all this cue has?
    couple, kept, turned: see above; kept is the mean over the scenes touched, of the rule that was
    away (back_) or of all rules or the worst one (mixed_). sparks_kept = share of the rests,
    counted per cue, that a Spark still alive at the end was born for. picked = when another scene
    was put up, how often it was the right one. The rest as in experiment 4."""
    pairs = [(tuple(c), tuple(r)) for c, r in row["pairs"]]
    got = [[reading(np.array(h, float) / TRIES, pairs, s) for s, h in enumerate(t["hits"])]
           for t in row["tests"]]  # fmt: skip
    q: dict[str, float] = {}
    for k, name in enumerate(("first", "couple")):
        q[f"mixed_{name}"] = float(np.mean([g[k] for g in got[0]]))
        for s in (0, 1):
            q[f"back{s}_{name}"] = float(got[1 + s][s][k])
        q[f"back_{name}"] = (q[f"back0_{name}"] + q[f"back1_{name}"]) / 2
    hits = [np.array(t["hits"], float) / TRIES for t in row["tests"]]
    q["mixed_turned"] = float(np.mean([turned(hits[0], pairs, s) for s in range(len(hits[0]))]))
    q["back_turned"] = (turned(hits[1], pairs, 0) + turned(hits[2], pairs, 1)) / 2
    kept = np.array([[g[2] for g in t] for t in got]).mean(1)  # (reading, rule)
    q["mixed_kept"], q["mixed_kept_worst"] = float(kept[0].mean()), float(kept[0].min())
    q["back_kept"] = float(kept[1, 0] + kept[2, 1]) / 2
    known = {pairs["XYZW".index(b[1][0]) * 3 + int(b[1][1])] for b in row["births"]
             if b[2] is None and b[1][0] in "XYZW"}  # fmt: skip
    q["sparks_kept"] = len(known & set(pairs)) / len(set(pairs))
    q["back_does"] = float(min(q["back0_couple"], q["back1_couple"]) > 0.5)
    q["mixed_does"] = float(min(g[1] for g in got[0]) > 0.5)
    stood = np.array(row["stood"]).reshape(len(row["where"]), -1)
    wrong = stood.min(1) < 1
    q["misheard"] = float(wrong.mean())
    q["late_right"] = float(stood[wrong][:, 2:].mean()) if wrong.any() else 1.0
    q["doubted"] = float(len(row["doubts"]))
    q["picked"] = float(np.mean(row["picked"])) if row["picked"] else 1.0
    q["alive"] = float(row["tests"][-1]["alive"])
    q["hz"], q["max_hz"] = float(np.mean(row["hz"])), max(row["hz"])
    return q


if __name__ == "__main__":
    main(__doc__, ARMS, PLANS, job, quantities, "exp5")
