"""Checks for experiment 3 of spark-differentiation."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from exp3 import BLOCK, CASES, LIVES, events, lasting, leaning  # noqa: E402
from lab import LEFT, RIGHT  # noqa: E402
from run import world_events  # noqa: E402


def side(place: tuple[int, ...]) -> str:
    return "L" if max(place) < 8 else "R"


def test_the_first_two_minutes_are_the_life_of_experiment_1():
    for world in "LR":
        assert events(2, world, 5, 2)[:BLOCK] == list(world_events(world, 5))


def test_more_experience_keeps_the_same_nine_to_one():
    for places in (2, 8):
        for world, own in (("L", "L"), ("R", "R")):
            life = events(places, world, 7, 5)
            assert len(life) == 5 * BLOCK
            for b in range(5):
                part = [side(p) for p in life[b * BLOCK : (b + 1) * BLOCK]]
                assert part.count(own) == BLOCK * 9 // 10
            assert len(set(life)) == places
            assert all(len(p) == 5 and 0 <= min(p) and max(p) <= 15 for p in life)
    assert set(events(2, "L", 7, 1)) == {LEFT, RIGHT}


def test_the_two_worlds_are_poked_at_the_same_moments_on_opposite_sides():
    for places in (2, 8):
        a, b = events(places, "L", 3, 2), events(places, "R", 3, 2)
        assert all(side(p) != side(q) for p, q in zip(a, b, strict=True))


def test_old_has_as_much_experience_as_two_minutes_and_ends_at_ten():
    _, wait, blocks, looks = LIVES["old"]
    assert (blocks, looks, 2 * (wait + blocks)) == (1, (2,), 10)
    assert set(CASES) >= {"two_2", "two_10", "many_10", "old_2"}


def test_lasting_is_one_for_the_same_life_and_zero_for_a_new_one():
    rng = np.random.default_rng(0)
    shape = (8, 2, 100, 6)
    life, new = rng.standard_normal(shape), rng.standard_normal(shape)

    def read(x: np.ndarray) -> list[np.ndarray]:
        return [x + rng.standard_normal(shape) for _ in range(2)]

    assert lasting(read(life), read(life)) == pytest.approx(1.0, abs=0.1)
    assert lasting(read(life), read(new)) == pytest.approx(0.0, abs=0.1)


def test_leaning_is_a_share_of_the_whole_answer():
    one = {f"{k}_{c}": v for c in CASES for k, v in (
        ("spikes_world", 2.0), ("spikes_world_rested", 1.0), ("spikes_match", 3.0),
        ("answer", 10.0), ("answer_rested", 20.0))}  # fmt: skip
    m = leaning({1: one, 2: one})
    assert m["leans_world_two_2"] == pytest.approx(0.2)
    assert m["leans_world_rested_two_2"] == pytest.approx(0.05)
    assert m["leans_match_many_10_low"] == pytest.approx(0.3)
