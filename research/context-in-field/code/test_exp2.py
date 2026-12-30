"""Hand-run checks: python -m pytest research/context-in-field/code/test_exp2.py"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import exp2  # noqa: E402
from scene import TAP, stimuli  # noqa: E402

SEED = 1


def test_told_the_ring_that_is_named_goes_and_no_ear_is_heard() -> None:
    life = exp2.Lone(SEED, exp2.Told(), 20000, SEED)
    scenes = stimuli(SEED, 4, True)[1]
    life.run(3000)
    for s in scenes:
        for _ in range(2):
            life.touch(s, "scene")
            life.run(TAP - 2)
    life.run(200)
    rings = list(life.rings)
    assert len(rings) >= 3
    for ring in (rings[0], rings[2], rings[0]):
        life.change(ring)
        life.run(300)
        assert life.stands == ring
        life.touch(scenes[1], "scene")  # its ear would start ring 1
        life.run(300)
        assert life.stands == ring


def test_a_short_life_of_every_arm_can_be_read() -> None:
    plan = exp2.replace(exp2.PLANS["alike"], visits=8, learn=4, tests=(4, 6))
    exp2.PLANS["short"] = plan
    rows = exp2.job((SEED, tuple(exp2.ARMS), "short"))
    del exp2.PLANS["short"]
    got = {r["arm"]: exp2.quantities(r) for r in rows}
    assert set(got) == set(exp2.ARMS)
    assert all(np.isfinite(list(q.values())).all() for q in got.values())
    assert got["ring_told"]["misheard"] <= 0.5  # only before the rings are there
