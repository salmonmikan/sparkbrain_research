"""Hand-run checks: python -m pytest research/use-dependent-forgetting/code/test_shapes.py"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2] / "src")]

from fast import FastLive, reshape  # noqa: E402
from life import PLACES, life  # noqa: E402
from other_fields import ARMS, OWN, SHAPES, choose, own  # noqa: E402
from refill import R  # noqa: E402
from rule import UsePlasticity, UseRule  # noqa: E402
from shapes import MATCH_WIRINGS, RUNTIME, input_total  # noqa: E402

from sparkbrain.runtime import FieldPhysics, LiveField, poke, stroke  # noqa: E402


def test_the_runtimes_shape_is_the_runtimes_field() -> None:
    assert {p: RUNTIME.place(p) for p in PLACES} == PLACES

    def mech() -> UsePlasticity:
        return UsePlasticity(UseRule(**ARMS[R]))

    a, b = (life(3, "left", mech, checks=(5000,), topology=52, shape=s) for s in (None, RUNTIME))
    assert a.keys() == b.keys()
    for k in a:
        assert np.array_equal(a[k], b[k]), k


@pytest.mark.skipif(sys.version_info < (3, 12), reason="sum() of floats differs before 3.12")
@pytest.mark.parametrize("arm", ARMS)
@pytest.mark.parametrize("name", SHAPES)
def test_fast_field_is_spike_for_spike_the_slow_one(name: str, arm: str) -> None:
    shape, rule = SHAPES[name], ARMS[arm]
    physics = shape.physics()
    live = reshape(LiveField(physics, noise_seed=77, topology_seed=55), shape)
    if rule is not None:
        live.add_mechanism(UsePlasticity(UseRule(**rule)))
    mech = None if rule is None else UsePlasticity(UseRule(**rule))
    fast = FastLive(physics, 77, mech, 4000, 55, shape)
    for schedule, ms in ((None, 500), (stroke("forward", width=shape.width), 700),
                         (poke(shape.place("right")), 800)):  # fmt: skip
        if schedule is not None:
            live.inject(schedule)
            fast.inject(schedule)
        slow = [len(live.step()) for _ in range(ms)]
        assert fast.run(ms).tolist() == slow
    assert sum(slow) > 0


@pytest.mark.parametrize("name", SHAPES)
def test_places_are_mirrored_and_input_is_matched(name: str) -> None:
    shape = SHAPES[name]
    left, right = shape.place("left"), shape.place("right")
    assert not set(left) & set(right)
    assert [shape.width - 1 - x for x in reversed(left)] == list(right)
    runtime = LiveField(FieldPhysics()).physics
    here = np.mean([input_total(shape.build(shape.physics(), t)) for t in MATCH_WIRINGS])
    want = np.mean([input_total(RUNTIME.build(runtime, t)) for t in MATCH_WIRINGS])
    assert (abs(here / want - 1) < 1e-9) == shape.matched


def test_choose_skips_places_without_connections_of_their_own() -> None:
    taken, skipped = choose("denser", 51)
    assert len(taken) == 8 and skipped
    assert all(own("denser", t) >= OWN for t in taken)
    assert all(own("denser", t) < OWN for t in skipped)
