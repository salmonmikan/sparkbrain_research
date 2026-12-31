"""Experiment 11: no scene is ever announced, and now and then a rest comes that isn't this
scene's. Are the scenes found, kept and used all the same?

    python research/context-in-field/code/slips.py --out OUT --seeds 9000 9024
    python research/context-in-field/code/slips.py --out OUT --check      # recompute from raw

The life of experiment 10, but at one cue in ten the rest is the other one, which this cue has
in other scenes. ``found`` is the field of experiment 10, in which one such rest is enough for a
doubt to stop the ring. ``calm``: the doubts listen to the sures instead of the memos, so what
speaks against the scene has to come twice running, and so do the rests a seat is taken for.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import exp1
import numpy as np
import unsaid
from clue import Clues
from exp2 import Told
from unsaid import Unsaid

ARMS = {
    "found": exp1.Arm(Unsaid()),
    "calm": exp1.Arm(Unsaid(calm=True, once=True)),
    "still": exp1.Arm(Unsaid()),  # found, in a world without slips
    "blind": exp1.Arm(Clues(clue=False)),
    "told": exp1.Arm(Told()),  # scenes are touched, and the program sets the ring
}


@dataclass(frozen=True)
class Plan(unsaid.Plan):
    slip: float = 0.1


PLANS = {"slips": Plan(320, 80, tuple(ARMS))}


def job(args: tuple[int, tuple[str, ...], str]) -> list[dict[str, Any]]:
    seed, arms, part = args
    plan = PLANS[part]
    return [{"seed": seed, "arm": a, "slip": (slip := 0.0 if a == "still" else plan.slip),
             **unsaid.live(seed, a, plan, ARMS[a], slip)} for a in arms]  # fmt: skip


def ideal(row: dict[str, Any]) -> list[list[int]]:
    """The best guess before each cue, from the rests alone, for one who knows the pairs, the
    scenes, how often rests slip and how often scenes change, but not when a visit begins (a
    scene is taken to end with one chance in eight at every cue). A mark to compare with, not a
    part of the field."""
    pairs, n, slip = row["pairs"], len(row["where"]), max(row["slip"], 1e-6)
    odd = row.get("odd") or np.zeros((n, 6), int).tolist()
    p, out = np.full(4, 0.25), []
    for v, s in enumerate(row["where"]):
        out.append([])
        for k, i in enumerate(i for cycle in row["order"][v] for i in cycle):
            out[-1].append(int(p.argmax()))
            fits = np.array([pairs[i + 3 * c][1] == pairs[i + 3 * s][1] for c in range(4)])
            p = p * np.where(fits != bool(odd[v][k]), 1 - slip, slip)
            p = 0.875 * p / p.sum() + 0.125 / 4
    return out


def quantities(row: dict[str, Any]) -> dict[str, float]:
    """Those of experiment 10, and best_*: what ``ideal`` reaches in the very same visits."""
    where, start, guess = row["where"], row["read_part"], ideal(row)
    q = unsaid.quantities(row)
    for name, k in (("turn", 4), ("stay", 5)):
        at = [v for v in range(start, len(where)) if (where[v] == where[v - 1]) == (name == "stay")]
        q[f"best_{name}_{k}"] = float(np.mean([guess[v][k] == where[v] for v in at]))
    return q


if __name__ == "__main__":
    exp1.main(__doc__, ARMS, PLANS, job, quantities, "slips", (9000, 9024))
