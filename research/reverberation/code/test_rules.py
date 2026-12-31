"""``rules.py`` is the 2026-12-17 comparison, only faster. Run by hand:
``python -m pytest research/reverberation/code/test_rules.py`` (about a minute)."""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import rules  # noqa: E402  (first: it puts scripts/ on the path)
import rules_judge  # noqa: E402

er = rules.er

SAME = [a for a in rules.ARMS if a != "noise_stops"]


@pytest.mark.parametrize("arm", SAME)
def test_a_cell_is_the_old_cell(arm: str) -> None:
    physics = replace(er.Physics(exc_gain=3.0, inhibition=4.0), **rules.ARMS[arm])
    old = er.exp2_cell(physics, 2, warm_ms=1500, after_ms=rules.AFTER_MS)
    new = rules.cell(41, 2, 3.0, arm, 1500)
    for key in ("pop_stim", "pop_ctrl", "outcome", "lifetime_ms", "ctrl_rate_hz"):
        assert new[key] == old[key], key


def test_noise_stops_is_the_full_field_until_the_stroke() -> None:
    full, stops = (rules.cell(23, 0, 3.0, arm, 1500) for arm in ("all", "noise_stops"))
    assert full["warm_rate_hz"] == stops["warm_rate_hz"] > 0
    assert full["pop_ctrl"] != stops["pop_ctrl"]


def test_again_tells_staying_from_moving() -> None:
    n = er.N_UNITS
    still, moving = np.zeros((400, n)), np.zeros((400, n))
    for t in range(400):
        still[t, 40:44] = 1
        moving[t, [(4 * (t // rules.LAG) + k) % n for k in range(4)]] = 1
    assert rules.again(still)["same"] == pytest.approx(n / 4)
    assert rules.again(moving)["same"] == 0
    assert rules.again(moving)["near"] > 1
    assert np.isnan(rules.again(np.zeros((400, n)))["same"])


def test_judge_reads_planted_effects() -> None:
    rows = []
    for w in range(12):
        for s in range(2):
            for arm in rules.ARMS:
                row = {"wiring": w, "seed": s, "gain": 3.0, "warm_ms": 3000, "arm": arm}
                row |= {"outcome": "reverberated", "stroke_fired": 50, "ctrl_rate_hz": 5.0}
                row |= {"lifetime_ms": 60 + w, "same": 2.0, "near": 2.0}
                if arm == "no_inhibition":
                    row["outcome"] = "runaway"
                if arm == "no_noise":
                    row["lifetime_ms"] = 700
                rows.append(row)
    lines = rules_judge.judge(rows, 3.0, 3000)["lines"]
    assert {k for k, v in lines.items() if v} == {
        "inhibition_holds",
        "noise_shortens",
        "noise_by_its_past",
    }
