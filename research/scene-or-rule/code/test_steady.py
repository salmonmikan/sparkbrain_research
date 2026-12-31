"""Hand-run checks: python -m pytest research/scene-or-rule/code/test_steady.py"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import outgrow  # noqa: E402
from ring import LOOP  # noqa: E402
from steady import Steady, Steadying  # noqa: E402
from test_change import World  # noqa: E402

SEED = 5


def grown() -> World:
    w = World(Steady(SEED, Steadying(), 2_000_000, SEED))
    for s in w.rng.integers(0, 4, 200).tolist():
        w.visit(s)
        if all(any(w.has(e) == w.three(k) for e in w.life.ears) for k in range(4)):
            return w
    raise AssertionError("not every scene got a seat")


def test_a_doubt_while_no_ring_goes_says_nothing_about_a_seat() -> None:
    life = grown().life
    ear = next(e for e in life.ears if e not in life.free)
    ring = next(r for r, e in life.ear_of.items() if e == ear)
    was, t = life.wear[ear], life.g.t
    life.rings[ring].fired.append(t - LOOP - 50.0)
    life.doubts[ear].fired.append(t)
    life.run(1)
    assert life.wear[ear] == was
    life.rings[ring].fired.append(t - 5.0)
    life.doubts[ear].fired.append(t + 0.5)
    life.run(1)
    assert life.wear[ear] > was


def test_the_exceptions_change_nothing_but_the_rests() -> None:
    tiny = {"calm": 0.0, "odd": 0.5}
    try:
        for name, odd in tiny.items():
            outgrow.PLANS[name] = outgrow.Away(8, 4, 8, 2, ("shed",), 5, 6, odd=odd)
        calm, odd = (outgrow.job((SEED, "shed", name)) for name in tiny)
        assert all(calm[k] == odd[k] for k in ("where", "changes", "lives", "gone_scene"))
        assert len(calm["alive"]) == len(odd["alive"]) == 51
        assert calm["reads"] != odd["reads"]
    finally:
        for name in tiny:
            outgrow.PLANS.pop(name, None)


def test_steady_can_be_read() -> None:
    outgrow.PLANS["tiny"] = outgrow.Away(8, 4, 8, 2, ("steady",), 5, 6, odd=0.1)
    try:
        q = outgrow.quantities(outgrow.job((SEED, "steady", "tiny")))
        assert {"grew", "many", "first", "away_lives"} <= set(q)
        assert all(np.isfinite(x) for x in q.values())
    finally:
        del outgrow.PLANS["tiny"]
