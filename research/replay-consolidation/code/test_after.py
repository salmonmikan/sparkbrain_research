"""The lines of experiment 5, and what is done aside leaves the field as it is."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import after
import give
import keep
import over
from keep import order

TOP, PHYSICS = 34, order.FieldPhysics(inhibition=2.0)


def test_aside_leaves_the_field_alone(monkeypatch):
    monkeypatch.setattr(over, "WAIT_S", 1)
    give.install()

    def silent(live):
        keep.hear(live, np.zeros(0), np.zeros(0, np.int32), 20_000)
        return live._get()[0]

    live, same = (give.lived(3, "LMR", TOP, PHYSICS, "f10", 30_000) for _ in range(2))
    was = live._get()[0].copy()
    faded = after.aside(lambda: silent(live))
    assert np.array_equal(live._get()[0], was) and faded.sum() < was.sum()
    live.run(5_000)
    same.run(5_000)
    assert np.array_equal(live._get()[0], same._get()[0])
    assert np.array_equal(faded, silent(give.lived(3, "LMR", TOP, PHYSICS, "f10", 30_000)))


def test_a_failure_aside_is_not_silent():
    with pytest.raises(EOFError):
        after.aside(lambda: 1 / 0)


def test_the_lines(monkeypatch):
    def answer(first, second, lives=(0.2, 0.1, 0.3)):
        got = dict(first_kept=first, second_kept=second, second_counts=lives)
        got |= dict(first_lives=lives, second_lives=lives)
        monkeypatch.setattr(after.keep, "means", lambda rows, pairs, level: dict(got))
        return after.over_wirings([])["verdict"]["answer"]

    flat, down, wide = [0.0, -0.04, 0.04], [-0.2, -0.3, -0.1], [-0.02, -0.08, 0.04]
    slightly = [-0.02, -0.03, -0.01]
    assert answer(flat, flat) == answer(flat, slightly) == "both"
    assert answer(flat, flat, lives=(0.1, -0.1, 0.3)) == "open"
    assert answer(flat, down) == answer(down, flat) == "one"
    assert answer(down, down) == "neither"
    assert answer(flat, wide) == answer(down, wide) == "open"
