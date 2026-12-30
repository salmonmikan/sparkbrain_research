"""Checks for experiment 11 of spark-differentiation."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from exp11 import LIVES, Raw, numbers  # noqa: E402


def made_up(age: float, experience: float) -> Raw:
    """What is lost without a group: ``age`` on the side that was not the later one without elder
    and on the later side without young, whatever they lived; ``experience`` on a group's own side
    of the first (elder) or later (young) life."""
    t, s = 5, 4
    wobble = 1 + 0.01 * np.random.default_rng(3).standard_normal((t, s, 1, 1))
    raw: Raw = {"meta": np.ones((t, s, 6, 2))}
    for k in ("elder", "young"):
        lost = np.zeros((6, 2))
        for i, (a, b) in enumerate(LIVES):
            later = "LR".index(b)
            lost[i, 1 - later if k == "elder" else later] += age
            own = a if k == "elder" else b
            if own in "LR":
                lost[i, "LR".index(own)] += experience
        raw[f"wire_{k}"] = np.ones((t, s, 6, 3))
        for c in ("", "all_"):
            whole = np.broadcast_to([200.0, 150.0], (6, 2))
            raw[f"cut_{c}{k}"] = wobble * np.concatenate([whole, whole * (1 - lost)], 1)
    return raw


def test_experience_is_told_from_age():
    m = numbers(made_up(0.0, 0.2))[1]
    assert m["first_elder"] == pytest.approx(0.2)
    assert m["later_young"] == pytest.approx(0.2)
    assert m["later_elder"] == pytest.approx(0, abs=1e-9)
    assert m["other_side_elder_minus_young_lived_minus_quiet"] == pytest.approx(0.2)
    met = {k.split("_")[1] for k, v in m.items() if v and k.startswith("line_") and "all" not in k}
    assert met == {"E1", "E2", "E3", "E4", "Q1", "Q2n", "Q3"}


def test_age_alone_does_not_pass_for_a_first_experience():
    m = numbers(made_up(0.2, 0.0))[1]
    assert m["first_elder"] == pytest.approx(0, abs=1e-9)
    assert m["other_side_quiet_elder_minus_young"] == pytest.approx(0.2)
    assert m["other_side_elder_minus_young_lived_minus_quiet"] == pytest.approx(0, abs=1e-9)
    assert not m["line_E1_elder_follow_the_first"]
    assert not m["line_Q1_a_quiet_start_takes_from_the_elders_lead"]
    assert m["line_Q2_after_a_quiet_start_elder_still_lead_there"]
