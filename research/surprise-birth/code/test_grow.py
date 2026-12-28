"""Hand-run checks: python -m pytest research/surprise-birth/code/test_grow.py"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path[:0] = [str(Path(__file__).resolve().parent)]

from grow import Growing  # noqa: E402
from life import Birth, Life  # noqa: E402

from sparkbrain.runtime import LiveField, UsePlasticity, UseRule, poke, stroke  # noqa: E402

MECHS = {
    "off": None,
    "use": UseRule(idle=1.0),
    "slow": UseRule(idle=0.03, forget=0.25),
}


@pytest.mark.skipif(sys.version_info < (3, 12), reason="sum() of floats differs before 3.12")
@pytest.mark.parametrize("name", MECHS)
@pytest.mark.parametrize("topology", [41, 7])
def test_without_births_it_is_spike_for_spike_the_runtime(name: str, topology: int) -> None:
    rule = MECHS[name]
    mechanisms = [] if rule is None else [UsePlasticity(rule)]
    live = LiveField(noise_seed=77, topology_seed=topology, mechanisms=mechanisms)
    fast = Growing(77, 4000, rule, topology_seed=topology)
    for schedule, ms in ((None, 1000), (stroke("forward"), 700), (poke((6, 7, 8)), 2300)):
        if schedule is not None:
            live.inject(schedule)
            fast.inject(schedule)
        slow = [(t, u) for _ in range(ms) for t, u in live.step()]
        t, u, _ = fast.run(ms)
        assert slow
        assert list(zip(t.tolist(), u.tolist(), strict=True)) == slow
    state = fast.state()
    for i, e in enumerate(live.field.connections.values()):
        assert e.weight == state["w"][i]


def test_a_frozen_copy_runs_on_its_own_clock_and_leaves_the_life_alone() -> None:
    rule = UseRule(idle=0.03, forget=0.25)
    one, two = Growing(5, 2000, rule), Growing(5, 2000, rule)
    one.run(1000)
    two.run(1000)
    twin = one.frozen(9, 300)
    before = twin.state()["w"].copy()
    twin.run(100)
    twin.inject(poke((1, 2, 3)))
    t, u, _ = twin.run(200)
    assert {one.receptors[r] for r in (1, 2, 3)} <= {
        int(x) for x, at in zip(u, t, strict=True) if 100 <= at < 101
    }
    assert np.array_equal(twin.state()["w"], before)
    for a, b in zip(one.run(1000), two.run(1000), strict=True):
        assert np.array_equal(a, b)


def test_a_born_unit_fires_on_its_inputs_together_and_fires_its_target_later() -> None:
    from sparkbrain.runtime import FieldPhysics

    g = Growing(1, 2000, None, FieldPhysics(noise_rate_hz=0.0, exc_gain=0.0, inhibition=0.0))
    row = g.receptors
    unit = g.birth((row[:3], [0.41] * 3, [3.0] * 3), ([row[9]], [1.2], [20.0]),
                   threshold=0.8, homeo=False, apart=True)  # fmt: skip
    assert unit == 128
    g.inject(poke((0, 1, 2)))
    t, u, _ = g.run(50)
    assert {int(a): float(b) for a, b in zip(u, t, strict=True)} == {
        row[0]: 0.0, row[1]: 0.0, row[2]: 0.0, unit: 3.0, row[9]: 23.0}  # fmt: skip
    g.run(850)
    g.inject(poke((0, 1)))
    assert unit in g.run(50)[1]  # two of the three just reach the threshold
    g.death(unit)
    g.inject(poke((0, 1, 2)))
    assert set(g.run(50)[1].tolist()) == {row[0], row[1], row[2]}


def _pair(life: Life, label: str) -> None:
    life.touch((1, 2, 3), label + ":cue")
    life.run(22)
    life.touch((9, 11, 13), label)
    life.run(1500)


def test_one_pair_gets_one_unit_and_being_right_keeps_it() -> None:
    life = Life(3, Birth(), UseRule(idle=0.03, forget=0.25), 60_000)
    life.run(2000)
    for _ in range(20):
        _pair(life, "a")
    assert [s.label for s in life.sparks].count("a") == 1
    spark = next(s for s in life.sparks if s.label == "a")
    state = life.g.state()
    kept = state["w"][state["src"] == spark.unit].max()
    assert spark.died is None and kept > 0.8 * life.birth.push


def test_a_unit_whose_announcement_never_comes_true_goes() -> None:
    life = Life(3, Birth(), UseRule(idle=0.03, forget=1.0), 80_000)
    life.run(2000)
    _pair(life, "a")
    assert len(life.at) == 1
    life.run(75_000)
    assert not life.at and life.sparks[0].died
