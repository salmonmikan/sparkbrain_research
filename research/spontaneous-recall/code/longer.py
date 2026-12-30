"""Is the less mixing way of growing still ahead when the teaching is four times as long?

    python research/spontaneous-recall/code/longer.py --out DIR --topology 10000
    python research/spontaneous-recall/code/longer.py --out DIR --check       # from raw
    python research/spontaneous-recall/code/longer.py --out DIR --across ROOT # all wirings

Experiment 8 again (unmixed.py), with the length of the teaching changed as well. "short" is the
20 rounds per order of every experiment before, "long" is 80. "none" grows a connection for every
pair that fires in turn; "two" only where the stimulus made the later unit fire.
Lines: ../notes/exp9_plan_20261231.md.
"""

from __future__ import annotations

import sys
from typing import Any

import late
import numpy as np
import unmixed
from late import amount, two

FIRST, NEEDED, SEEDS = 10000, 100, (2200, 2204)
WAIT_MS = 0
ROUNDS = {"short": two.CYCLES, "long": 80}  # per order
MODES = ("none_short", "none_long", "two_long")
ABOUT = unmixed.ABOUT
ARMS = [(p, m) for p in two.PAIRS for m in MODES]
summarise = unmixed.summarise


def life(args: tuple[Any, ...]) -> tuple[Any, ...]:
    """As unmixed.life, taught for as long as the arm says."""
    seed, (arm, mode), *rest = args
    rule, length = mode.split("_")
    usual, two.CYCLES = two.CYCLES, ROUNDS[length]
    try:
        return unmixed.life((seed, (arm, rule), *rest))
    finally:
        two.CYCLES = usual


# ---------------------------------------------------------------- the lines of the plan

PAIRS = {"rule": ("two_long", "none_long"), "length": ("none_long", "none_short")}
LEVEL, LITTLE = 1 - 0.05 / len(PAIRS), 0.05


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Mean over wirings with a t interval, and the answer: "rule" on the share of clean fields."""

    def col(k: str) -> np.ndarray:
        return np.array([r[k] for r in rows], float)

    skip = ("topology", "usable", "at", "place_assembly", "runaway")
    out: dict[str, Any] = {"wirings": len(rows), "runaway": int(col("runaway").sum())}
    out |= {k: amount.interval(col(k), LEVEL) for k in rows[0] if k not in skip}
    verdict = {}
    for name, (a, b) in PAIRS.items():
        for k in ("clean", "both", "up", "mixed", "own"):
            out[f"{k}_{name}"] = amount.interval(col(f"{k}_{a}") - col(f"{k}_{b}"), LEVEL)
        _, low, high = out[f"clean_{name}"]
        verdict[name] = (
            "more" if low > 0 else "less" if high < 0 else "no_more" if high < LITTLE else "open"
        )
    half = [m for m in MODES if out[f"clean_{m}"][1] > 0.5]
    return out | {"verdict": verdict, "answer": verdict["rule"], "in_half_the_fields": half}


if __name__ == "__main__":
    late.main(sys.modules[__name__])
