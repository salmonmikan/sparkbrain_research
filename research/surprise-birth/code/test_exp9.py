"""Hand-run checks: python -m pytest research/surprise-birth/code/test_exp9.py"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path[:0] = [str(Path(__file__).resolve().parent)]

import exp3  # noqa: E402
import exp9  # noqa: E402
from run import RULES, give  # noqa: E402
from spaced import Spaced, Stay  # noqa: E402

PAIR = ((0, 1, 2), (8, 9, 10))
TAU = RULES["slow"].tau_ms / RULES["slow"].forget


def born(stay: Stay) -> Spaced:
    life = Spaced(5, *exp3.ARMS["reuse"], RULES["slow"], 400_000, stay=stay)
    life.run(3000)
    give(life, PAIR, "p")
    assert len(life.at) == 1
    return life


@pytest.mark.parametrize("stay", (Stay(), *exp9.RULES9.values()))
def test_how_long_a_newborn_lives(stay: Stay) -> None:
    """A Spark right only once: its strength, and when it dies, against the formula."""
    life = born(stay)
    (unit,), spark, t = life.at, life.sparks[0], life.g.t
    s = life.g.state()
    assert s["use"][s["src"] == unit] == pytest.approx(stay.start)
    assert (s["use"][(s["src"] != unit) & (s["dst"] != unit)] < 50).all()
    lives = TAU * stay.slower * (1 + stay.start) * math.log(1 / stay.die)
    life.run(20_000)
    s = life.g.state()
    faded = math.exp(-20_000 / (TAU * stay.slower * (1 + stay.start)))
    assert s["w"][s["src"] == unit] == pytest.approx(3.0 * faded, rel=0.02)
    life.run(int(lives) - 22_000)
    assert spark.died is None
    life.run(4000)
    assert spark.died == pytest.approx(t + lives, abs=2100)


def test_the_fields_own_links_fade_as_before() -> None:
    """The control slows Sparks only."""
    a, b = (born(Stay(slower=k)).g for k in (1.0, 4.0))
    a.run(200)
    b.run(200)
    x, y = a.state(), b.state()
    old = np.arange(a.m)
    assert np.allclose(x["w"][old], y["w"][old], rtol=1e-3)


def test_a_silent_spark_is_brought_back() -> None:
    life = born(Stay(much=4.0, die=1e-4))
    (unit,) = life.at
    life.run(150_000)
    s = life.g.state()
    assert s["w"][s["src"] == unit].max() < 0.01
    give(life, PAIR, "p")
    s = life.g.state()
    assert len(life.sparks) == 1
    assert s["w"][s["src"] == unit] == pytest.approx(3.0, rel=0.02)
    assert s["use"][s["src"] == unit] == pytest.approx(5.0, abs=0.05)
