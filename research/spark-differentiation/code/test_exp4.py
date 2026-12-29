"""Checks for experiment 4 of spark-differentiation: made-up lives with a known answer."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from exp3 import BLOCK, events  # noqa: E402
from exp4 import CASES, PLACE, SECOND, cross, parts, ratios  # noqa: E402

SEEDS = list(range(8))
SIGN = {"L": 1.0, "R": -1.0, "Q": 0.0}


def made_up(first: float, second: float, luck: float = 0.3) -> dict[str, float]:
    """Lives in which the first experience leaves ``first`` of the mark and the second ``second``."""
    rng = np.random.default_rng(1)
    values = {}
    for t in range(4):
        wiring, mark = rng.standard_normal((2, 100, 8))
        got: dict[Any, Any] = {}
        for s in SEEDS:
            for a in PLACE:
                own = wiring + luck * rng.standard_normal((100, 8))  # shared by all branches
                lives = [("start", a, SIGN[a])] + [
                    (c, a + b, first * SIGN[a] + second * SIGN[b])
                    for c in CASES[1:] for b in SECOND]  # fmt: skip
                for case, life, much in lives:
                    x = own + 0.3 * much * mark
                    got[case, t, s, life] = {"first": x, "second": x}
        values[t] = parts(got, t, SEEDS)
    p = {k: np.array([values[t][k] for t in values])[None] for k in values[0]}
    names = [f"{k}_{o}_{w}_{c}" for c in CASES[1:] for w in ("first", "second")
             for k, o in (("took", "own"), ("took", "other"), ("match", "own"),
                          ("answer", "own"), ("answer", "other"))]  # fmt: skip
    out = ratios(p, {k: np.ones((1, 4)) for k in names})
    return {k: float(v[0]) for k, v in out.items()}


@pytest.mark.parametrize(("first", "second", "decides"), [(1, 0, 1), (0, 1, 0), (1, 1, 0.5),
                                                           (0.2, 0.8, 0.2)])  # fmt: skip
def test_first_decides_reads_back_what_was_put_in(first, second, decides):
    m = made_up(first, second)
    assert m["first_decides_after_2"] == pytest.approx(decides, abs=0.05)
    assert m["start_mark_in_first_after_10"] == pytest.approx(first, abs=0.08)
    assert m["start_mark_in_second_after_10"] == pytest.approx(second, abs=0.08)
    assert m["start_mark_in_quiet_after_10"] == pytest.approx(first, abs=0.08)
    assert m["size_first_after_10"] == pytest.approx(first**2, abs=0.08)


def test_luck_that_the_branches_of_one_life_share_is_not_taken_for_a_mark():
    assert made_up(0, 1, luck=1.0)["size_first_after_2"] == pytest.approx(0, abs=0.15)


def test_cross_uses_only_pairs_of_different_lives():
    x, y = np.random.default_rng(2).standard_normal((2, 5, 7, 3))
    slow = np.mean([x[i] * y[j] for i in range(5) for j in range(5) if i != j], axis=(0, 1))
    assert cross(x, y) == pytest.approx(slow)


def test_the_second_experience_goes_on_where_experiment_3_did():
    left, right = events(2, "L", 9, 6), events(2, "R", 9, 6)
    assert left[:BLOCK] == events(2, "L", 9, 1)
    assert all(p != q for p, q in zip(left[BLOCK:], right[BLOCK:], strict=True))
