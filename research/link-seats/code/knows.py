#!/usr/bin/env python3
# ruff: noqa: E402, I001
"""An hour of resting and being taught in turn, for units that find out by themselves which of
their firing the stimulus caused directly.

    python research/link-seats/code/knows.py --out DIR --needed 60
    python research/link-seats/code/knows.py --out DIR --check    # summary.json from raw.npz

Rounds, places and looks are those of hour.py. All arms are ``own`` of touch.py, but links go on
being born at rest, as experiment 4 meant to have it (seats.touched, ``awake``). What differs is
which firing teaches while input arrives. ``told``: the directly caused, as the program knows it.
``felt``: the firing that the unit itself takes for directly caused. ``lot``: as large a share of
all firing, drawn by lot; only newborn fields. Lines: ../notes/exp5_plan_20270101.md.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import hour

import amount
import touch

LEVEL = 1 - 0.05 / 5  # two lines for each of two arms, and a difference
SHARE = 0.06  # of the firing during input teaches in ``lot``: about that of ``felt``, see plan
ARMS: dict[str, Any] = {
    "told": (hour.ARMS["both"], (touch.TICK_MS, True, True, "told")),
    "felt": (hour.ARMS["both"], (touch.TICK_MS, True, True, "felt")),
}
YOUNG: dict[str, Any] = {"lot": (hour.ARMS["both"], (touch.TICK_MS, True, True, SHARE))}


def taken_in(looks: np.ndarray, taught: np.ndarray) -> np.ndarray:
    """What one arm's newborn fields take in, wiring by wiring."""
    lead = hour.leads(looks, taught[:, -hour.LATE :])
    return (lead[..., 1] - lead[..., 0]).mean(1)


def summarise(raw: dict[str, np.ndarray]) -> dict[str, Any]:
    out, curves, _, _ = hour.by_arm(raw, ARMS, LEVEL)
    by_lot = taken_in(raw["young"][:, 0], raw["orders"])
    felt = taken_in(raw["newborn"][:, list(ARMS).index("felt")], raw["orders"])
    out["young_lot"] = amount.interval(by_lot, LEVEL)
    out["more_than_lot"] = amount.interval(felt - by_lot, LEVEL)
    for i, a in enumerate(ARMS):
        out[f"teaching_{a}"] = round(float(raw["counts"][:, i, -1, 3].mean()), 4)
    return out | {"curves": curves, "verdict": judge(out)}


def judge(out: dict[str, Any]) -> dict[str, Any]:
    """The lines of the plan."""
    lines = {f"{k}_{a}": hour.said(out[f"{k}_{a}"]) for a in ARMS for k in ("learns", "remembers")}
    answer = {}
    for a in ARMS:
        two = {lines[f"learns_{a}"], lines[f"remembers_{a}"]}
        answer[a] = "both" if two == {"met"} else "not both" if "missed" in two else "open"
    return lines | {"more_than_lot": hour.said(out["more_than_lot"]), "answer": answer}


if __name__ == "__main__":
    shown = {k: [str(x) for x in v[1]] for k, v in (ARMS | YOUNG).items()}
    fresh = (14801, 14981, 5800)
    hour.main("knows", __doc__, ARMS, summarise, fresh, {"touch": shown}, LEVEL, YOUNG)
