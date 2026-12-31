#!/usr/bin/env python3
# ruff: noqa: E402, I001
"""An hour of resting and being taught in turn, for a field that learns only from the firing the
stimulus caused directly: does it go on taking new orders in and still know the first one?

    python research/link-seats/code/touch.py --out DIR
    python research/link-seats/code/touch.py --out DIR --check    # summary.json from raw.npz

Rounds, places, looks and lines are those of hour.py; the arms are new. Both learn, while input
arrives, only at firings of the receiver that the stimulus caused directly (seats.touched). In
``direct`` links and their use fade with time, as in hour.py's ``both``. In ``own`` a unit's links
fade by its own clock, which moves on only when the stimulus fires it, and a link that had a part
in that firing does not age.
Lines: ../notes/exp4_plan_20261231.md.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import hour

import amount

LEVEL = 1 - 0.05 / 5  # two lines for each of two arms, and a difference
TICK_MS = 30_000.0  # how far a unit's clock moves on at each firing
# what seats.reopen is given, then what seats.touched is given
ARMS: dict[str, Any] = {
    "direct": (hour.ARMS["both"], (math.inf, False)),
    "own": (hour.ARMS["both"], (TICK_MS, True)),
}


def summarise(raw: dict[str, np.ndarray]) -> dict[str, Any]:
    out, curves, _, kept_half = hour.by_arm(raw, ARMS, LEVEL)
    for i, a in enumerate(ARMS):  # for reference: the first order before anything was taught
        before = [
            hour.lead(m[0, 0], o[0]) for m, o in zip(raw["looks"][:, i], raw["orders"], strict=True)
        ]
        out[f"untaught_{a}"] = amount.interval(np.array(before), LEVEL)
    out["keeps_more"] = amount.interval(kept_half["own"] - kept_half["direct"], LEVEL)
    return out | {"curves": curves, "verdict": judge(out)}


def judge(out: dict[str, Any]) -> dict[str, Any]:
    """The lines of the plan."""
    lines = {f"{k}_{a}": hour.said(out[f"{k}_{a}"]) for a in ARMS for k in ("learns", "remembers")}
    lines["keeps_more"] = hour.said(out["keeps_more"])
    both = [a for a in ARMS if lines[f"learns_{a}"] == lines[f"remembers_{a}"] == "met"]
    missed = [x for x in ("learns", "remembers") if lines[f"{x}_own"] == "missed"]
    answer = "own does both" if "own" in both else "own does not do both" if missed else "open"
    return lines | {"do_both": both, "answer": answer}


if __name__ == "__main__":
    touch = {k: [str(x) for x in v[1]] for k, v in ARMS.items()}
    hour.main("touch", __doc__, ARMS, summarise, (14601, 14721, 5600), {"touch": touch}, LEVEL)
