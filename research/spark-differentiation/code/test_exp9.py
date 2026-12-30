"""Checks for experiment 9 of spark-differentiation."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from exp3 import BLOCK, events  # noqa: E402
from exp9 import COUNTS, FIELDS, LIVES, TWINS, Raw, numbers  # noqa: E402
from lab import PLACES  # noqa: E402


def made_up(lost: dict[tuple[str, str], tuple[float, float]]) -> Raw:
    """The side of the first experience answers with 200, that of the second with 50. A group
    takes these parts of the first and of the second side with it."""
    t, s = 5, 3
    wobble = 1 + 0.01 * np.random.default_rng(1).standard_normal((t, s, 1, 1))
    raw: Raw = {}
    for f in FIELDS:
        raw[f"meta_{f}"] = np.ones((t, s, 2, 2))
        for c in COUNTS:
            for k in TWINS:
                a, b = lost.get((k, f), (0.0, 0.0))
                x, y = 200 * (1 - a), 50 * (1 - b)
                one = np.array([[200, 50, x, y], [50, 200, y, x]])  # lives LR and RL
                raw[f"cut_{c}{k}_{f}"] = wobble * one
    return raw


def test_each_side_is_read_back_whichever_place_it_was():
    m = numbers(made_up({("elder", "rival"): (0.2, 0.01), ("young", "rival"): (-0.01, 0.06)}))[1]
    assert m["lost_first_elder_rival"] == pytest.approx(0.2)
    assert m["lost_second_elder_rival"] == pytest.approx(0.01)
    assert m["lost_first_young_rival"] == pytest.approx(-0.01)
    assert m["lost_second_young_rival"] == pytest.approx(0.06)
    assert m["elder_minus_young_first_rival"] == pytest.approx(0.21)
    assert m["young_minus_elder_second_rival"] == pytest.approx(0.05)
    assert m["wirings_both_rival"] == 5
    met = {k for k, v in m.items() if k.startswith("line_S") and v}
    assert {k.split("_")[1] for k in met if "_rival_" in k} == {"S1", "S2", "S3", "S4"}
    assert m["line_W_quieting_widens_the_crossing"] == 1


def test_a_young_one_that_only_avoids_the_first_side_does_not_pass():
    m = numbers(made_up({("elder", "kept"): (0.2, 0.05), ("young", "kept"): (0.0, 0.05)}))[1]
    assert m["line_S2_kept_young_carries_the_second_side"] == 1
    assert m["line_S3_kept_elder_more_than_young_on_the_first"] == 1
    assert m["line_S4_kept_young_more_than_elder_on_the_second"] == 0
    assert m["line_S4n_kept_that_is_small_at_most"] == 1


def test_the_sides_are_swapped_between_the_two_experiences():
    sides = {"L": PLACES["left"], "R": PLACES["right"]}
    assert LIVES == (("L", "R"), ("R", "L"))
    for life in LIVES:
        for world in life:
            pokes = events(2, world, 1, 1)
            assert sum(p == sides[world] for p in pokes) == BLOCK * 9 // 10
