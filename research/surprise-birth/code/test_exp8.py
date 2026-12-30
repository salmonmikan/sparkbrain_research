"""Hand-run checks: python -m pytest research/surprise-birth/code/test_exp8.py"""

from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

sys.path[:0] = [str(Path(__file__).resolve().parent)]

import exp3  # noqa: E402
import exp7  # noqa: E402
import exp8  # noqa: E402
from long import through  # noqa: E402
from reuse import Reusing  # noqa: E402
from run import RULES, give  # noqa: E402
from spaced import Spaced, Stay  # noqa: E402

PAIR = ((0, 1, 2), (8, 9, 10))


def life_of(make: Any) -> Any:
    return through(77, exp3.OWN, RULES["slow"], 41, 3, make)[0]


def test_with_nothing_added_it_is_the_form_of_experiment_7() -> None:
    a = life_of(lambda seed, b, *rest: Reusing(seed, b, exp3.ARMS["reuse"][1], *rest))
    b = life_of(lambda seed, b, *rest: Spaced(seed, b, exp3.ARMS["reuse"][1], *rest, stay=Stay()))
    assert a.rate == b.rate and a.alive == b.alive and len(a.sparks) > 5
    assert [(s.t, s.died, s.fired) for s in a.sparks] == [(s.t, s.died, s.fired) for s in b.sparks]
    x, y = a.g.state(), b.g.state()
    assert all(np.array_equal(x[k], y[k]) for k in x)


@pytest.mark.parametrize("stay", (Stay(), Stay(much=4.0), Stay(flat=1.5), Stay(much=2.0, flat=0.5)))
def test_what_a_coming_adds(stay: Stay) -> None:
    """Three comings, 1 s and then 20 s apart: use and strength against the formula."""
    rule = RULES["slow"]
    tau = rule.tau_ms / rule.forget
    life = Spaced(5, *exp3.ARMS["reuse"], rule, 60_000, stay=stay)
    life.run(3000)
    give(life, PAIR, "p")
    (unit,) = life.at
    use = 0.0
    for wait in (1000, 20_000):
        t = life.g.t
        life.run(wait)
        mine = life.g.state()
        w = mine["w"][mine["src"] == unit]
        # forgetting goes by the 10 ms or more, so the strength is close to the formula
        assert w == pytest.approx(3.0 * math.exp(-wait / (tau * (1 + use))), rel=0.05)
        assert life.g.t == t + wait
        give(life, PAIR, "p")
        after = life.g.state()
        faded = 1 - w / 3.0
        use += 1 + stay.flat + stay.much * float(faded.mean())
        assert after["use"][after["src"] == unit] == pytest.approx(use, abs=0.05)
        use = float(after["use"][after["src"] == unit].mean())
    assert len(life.sparks) == 1


def test_the_same_life_whatever_is_asked(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(exp7, "SPAN", 1.0)
    monkeypatch.setitem(exp7.PLANS, "grow", (1.0, 0.5, 0.0))
    monkeypatch.setattr(exp7, "TIMES", 3)
    kept = ("before", "used", "hard", "alive", "max_hz")
    got = []
    for ask, cost in (((0, 0.2, 0.4), 0.2), ((0.4,), 9)):
        monkeypatch.setattr(exp8, "ASK", ask)
        monkeypatch.setattr(exp8, "COST", cost)
        got.append(exp8.lived((77, ("faded_grow", "flat_grow"), 41, exp8.RULES8)))
    for a, b in zip(*got, strict=True):
        assert [a[k] for k in kept] == [b[k] for k in kept]
        assert a["after"][-1] == b["after"][-1]
        assert "stay" in a and "stay" not in b
