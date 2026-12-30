"""Checks for experiment 13 of spark-differentiation."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from exp13 import CELLS, GAPS, KINDS, Raw, numbers  # noqa: E402


def made_up(lost: dict[str, float], own: float = 0.0, stand_in: float = 0.0) -> Raw:
    """``lost``: the part of the answer that goes with the newborns of each cell, ``own`` more on
    the side of the part they were born into; ``stand_in`` is what the earlier ones make up for."""
    t, s = 6, 2
    wobble = 1 + 0.01 * np.random.default_rng(4).standard_normal((t, s, 1, 1))
    whole = np.broadcast_to([200.0, 150.0], (4, 2))
    side = np.array([[1, -1], [-1, 1], [1, -1], [-1, 1]]) * own / 2
    raw: Raw = {}
    for cell, (_, earlier) in CELLS.items():
        part = lost[cell] + side
        for c in ("", "all_"):
            raw[f"cut_{c}{cell}"] = wobble * np.concatenate([whole, whole * (1 - part)], 1)
        if earlier:
            left = whole * 0.7
            gone = left - whole * (part + stand_in)
            raw[f"given_{cell}"] = wobble * np.concatenate([left, gone], 1)
        raw[f"wire_{cell}"] = np.ones((t, s, 4, 2)) * (1 + lost[cell]) * wobble
        raw[f"meta_{cell}"] = np.ones((t, s, 4, 2))
    return raw


def test_only_the_age_of_the_field():
    m = numbers(made_up({k: 0.1 if k.startswith("early") else 0.02 for k in CELLS}, 0.06))[1]
    for k in KINDS:
        assert m[f"line_A_{k}_age_none_takes"] and m[f"line_A_{k}_age_one_takes"]
        assert not any(m[f"line_P_{k}_{g}_takes"] for g in GAPS if g.startswith("crowd"))
    assert m["whole_age_none"] == pytest.approx(-0.08)
    assert m["own_early_none"] == pytest.approx(0.06)
    assert m["line_U_whole_late_none_is_used"]


def test_only_the_generations_before():
    m = numbers(made_up({k: 0.1 if k.endswith("none") else 0.0 for k in CELLS}))[1]
    for k in KINDS:
        assert not m[f"line_A_{k}_age_none_takes"] and not m[f"line_A_{k}_age_one_takes"]
        assert all(m[f"line_P_{k}_{g}_takes"] for g in GAPS if g.startswith("crowd"))
    assert not m["line_U_whole_late_two_is_used"]


def test_standing_in_is_seen_only_when_the_earlier_ones_are_silent():
    lost = {k: 0.1 if k.endswith("none") else 0.02 for k in CELLS}
    m = numbers(made_up(lost, stand_in=0.08))[1]
    assert m["line_P_whole_crowd_two_takes"]
    assert m["given_late_two"] == pytest.approx(0.1)
    assert m["given_crowd_two"] == pytest.approx(0, abs=1e-6)
