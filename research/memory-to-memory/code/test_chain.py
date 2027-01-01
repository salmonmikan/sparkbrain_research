"""What is taught when three memories are to be linked."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import chain


def test_memories_are_taught_apart_and_as_often():
    got = chain.lessons("turns", "X", 3)
    assert {x: got.count(x) for x in set(got)} == dict.fromkeys(
        ("AM", "CN", "MB", "ND", "BE", "DF"), 20
    )
    back = chain.lessons("back", "X", 3)
    for x, y in zip(got, back, strict=True):
        assert y == (x[::-1] if x in ("BE", "DF") else x)
    assert set(chain.lessons("whole", "Y", 3)) == {"AMBF", "CNDE"}


def test_eight_places_differ():
    share = np.zeros((46, 15))
    for s in range(45):
        share[s + 1, s // 3] = 1.0
    at = chain.choose(share, 1)
    assert len({x // 3 for x in at.values()}) == 8
    assert all(abs(at[a] - at[b]) <= 20 for a, b in chain.STEPS)
    assert chain.choose(share * 0.1, 1) == {}


def test_firing_after_the_window_does_not_count():
    groups = [np.arange(4), np.arange(4, 8)]
    u = np.arange(8)
    t = np.array([60.5] * 4 + [140.5] * 4)  # the second Assembly fires only after the window
    on = chain.came_on(t, u, groups)
    assert on.shape == (2, chain.WINDOW[1] - chain.WINDOW[0])
    assert on.any(1).tolist() == [True, False]


def test_more_rounds_begin_with_the_same_ones():
    one, four = chain.lessons("turns", "X", 3), chain.lessons("turns*4", "X", 3)
    assert four[: len(one)] == one and len(four) == 4 * len(one)
    assert {four.count(x) for x in set(four)} == {80}


def test_after_the_teaching_only_the_starts_or_nothing():
    for after, what in (("recall", {"A": 20, "C": 20}), ("rest", {"-": 40})):
        taught, all_ = chain.lessons("turns", "X", 3), chain.lessons(f"turns+{after}", "X", 3)
        more = all_[len(taught) :]
        assert all_[: len(taught)] == taught
        assert {x: more.count(x) for x in set(more)} == what
    assert chain.base.stroke("-", {}) == []
