"""Hand-run checks: python -m pytest research/use-dependent-forgetting/code/test_rule.py"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2] / "src")]

from fast import FastLive  # noqa: E402
from life import blocked, place_edges  # noqa: E402
from rule import UsePlasticity, UseRule  # noqa: E402

from sparkbrain.runtime import (  # noqa: E402
    CoFiringPlasticity,
    FieldPhysics,
    LiveField,
    poke,
    stroke,
)

MECHS = {
    "off": lambda: None,
    "cofire": lambda: CoFiringPlasticity(gate="on"),
    "cofire-input": lambda: CoFiringPlasticity(gate="input"),
    "use": lambda: UsePlasticity(UseRule(tau_ms=3000.0, use_tau_ms=8000.0)),
    "use-idle": lambda: UsePlasticity(UseRule(idle=0.1)),
    "input-use": lambda: UsePlasticity(UseRule(idle=0.1, idle_use=0.0)),
    "refill": lambda: UsePlasticity(UseRule(tau_ms=1000.0, refill_ms=300.0, refill_hz=6.0)),
    "rival": lambda: UsePlasticity(UseRule(tau_ms=3000.0, idle=0.1, rival=2.0)),
    "rival-half": lambda: UsePlasticity(UseRule(idle_use=0.0, refill_ms=300.0, rival=0.5)),
    "flat": lambda: UsePlasticity(UseRule(hold=0.0)),
}


def _weights(live: LiveField) -> np.ndarray:
    fresh = LiveField(live.physics, topology_seed=live.topology_seed)
    exc = {k for k, e in fresh.field.connections.items() if e.weight > 0}
    return np.array([live.field.connections[k].weight for k in sorted(exc)])


@pytest.mark.skipif(sys.version_info < (3, 12), reason="sum() of floats differs before 3.12")
@pytest.mark.parametrize("gain", [3.0, 3.5])
@pytest.mark.parametrize("name", MECHS)
@pytest.mark.parametrize("topology", [41, 55])
def test_fast_field_is_spike_for_spike_the_runtime(topology: int, name: str, gain: float) -> None:
    physics = FieldPhysics(exc_gain=gain)
    mech = MECHS[name]()
    live = LiveField(physics, noise_seed=77, topology_seed=topology,
                     mechanisms=[] if mech is None else [mech])  # fmt: skip
    fast = FastLive(physics, 77, MECHS[name](), 4000, topology)
    for schedule, ms in ((None, 1000), (stroke("forward"), 500), (stroke("backward"), 700),
                         (poke((6, 7, 8, 9)), 1500)):  # fmt: skip
        if schedule is not None:
            live.inject(schedule)
            fast.inject(schedule)
        slow = [len(live.step()) for _ in range(ms)]
        assert fast.run(ms).tolist() == slow
    assert sum(slow) > 0
    assert np.array_equal(fast.rel() * 0 + _weights(live), fast._get()[0])


@pytest.mark.skipif(sys.version_info < (3, 12), reason="sum() of floats differs before 3.12")
def test_fast_field_follows_a_forgetting_speed_switched_in_the_runtime() -> None:
    from sparkbrain.runtime import UsePlasticity as RuntimeUse
    from sparkbrain.runtime import UseRule as RuntimeRule

    mech = RuntimeUse(RuntimeRule())
    live = LiveField(noise_seed=77, mechanisms=[mech])
    fast = FastLive(FieldPhysics(), 77, UsePlasticity(UseRule(idle=0.03)), 3000)
    live.inject(stroke("forward"))
    fast.inject(stroke("forward"))
    for forget in (0.25, 1.0, 4.0):
        mech.forget = forget
        fast.set_tau(5000.0 / forget)
        assert fast.run(1000).tolist() == [len(live.step()) for _ in range(1000)]
    assert np.array_equal(_weights(live), fast._get()[0])


@pytest.mark.skipif(sys.version_info < (3, 12), reason="sum() of floats differs before 3.12")
def test_fast_field_follows_every_setting_switched_in_the_runtime() -> None:
    from sparkbrain.runtime import UsePlasticity as RuntimeUse
    from sparkbrain.runtime import UseRule as RuntimeRule

    mech = RuntimeUse(RuntimeRule())
    live = LiveField(noise_seed=78, mechanisms=[mech])
    fast = FastLive(FieldPhysics(), 78, UsePlasticity(UseRule(idle=0.03)), 6000)
    full = {"forget": 0.5, "idle": 0.01, "count": "input", "refill": 4.0}
    default = {"forget": 1.0, "idle": 0.03, "count": "all", "refill": 0.0}
    for new in (full, default, {**default, "refill": 12.0}):
        for name, value in new.items():
            setattr(mech, name, value)
        idle = new["idle"]
        fast.switch(
            UseRule(
                tau_ms=5000.0 / new["forget"],
                idle=idle,
                idle_use=0.0 if new["count"] == "input" else idle,
                refill_ms=1000.0 if new["refill"] else np.inf,
                refill_hz=new["refill"],
            )
        )
        live.inject(stroke("forward"))
        fast.inject(stroke("forward"))
        assert fast.run(2000).tolist() == [len(live.step()) for _ in range(2000)]
    assert np.array_equal(_weights(live), fast._get()[0])


def _pair(rule: UseRule) -> tuple[LiveField, UsePlasticity]:
    live = LiveField(FieldPhysics(noise_rate_hz=0.0))
    mech = UsePlasticity(rule)
    live.add_mechanism(mech)
    return live, mech


def test_much_used_connection_fades_slower() -> None:
    live, mech = _pair(UseRule(tau_ms=1000.0, hold=1.0))
    mech.use[0] = 9.0
    live.run(1000)  # nothing fires: only fading
    assert mech.edges[0].weight / mech.w0[0] == pytest.approx(np.exp(-0.1))
    assert mech.edges[1].weight / mech.w0[1] == pytest.approx(np.exp(-1.0))


def test_budget_is_a_ceiling_and_used_inputs_give_up_less() -> None:
    live, mech = _pair(UseRule())
    unit = next(u for u, rows in mech.incoming.items() if len(rows) >= 4)
    a, b, c, *_ = mech.incoming[unit]
    for i in (a, b):
        mech.edges[i].weight = mech.w0[a]
    mech.use[a] = 9.0
    before = mech.edges[a].weight
    mech.edges[c].weight += 0.5
    mech._keep_budget(mech.incoming[unit], mech.budget[unit])
    total = sum(mech.edges[i].weight for i in mech.incoming[unit])
    assert total <= mech.budget[unit] + 1e-9
    assert before - mech.edges[a].weight < before - mech.edges[b].weight


@pytest.mark.parametrize("extra", [{}, {"refill_ms": 300.0, "refill_hz": 6.0}])
def test_snapshot_round_trip(extra: dict[str, float]) -> None:
    a = LiveField(noise_seed=4, mechanisms=[UsePlasticity(UseRule(use_tau_ms=5000.0, **extra))])
    a.inject(stroke("forward"))
    a.run(730)
    snap = json.loads(json.dumps(a.state_dict()))
    b = LiveField.from_state_dict(snap, mechanisms=[UsePlasticity()])
    a.run(300)
    b.run(300)
    assert a.field.state_hash() == b.field.state_hash()
    assert a.mechanisms[0].use == b.mechanisms[0].use


def test_only_use_during_input_counts_when_idle_use_is_zero() -> None:
    rule = UseRule(idle=0.1, idle_use=0.0)
    fast = FastLive(FieldPhysics(), 77, UsePlasticity(rule), 4000)
    fast.run(1000)
    assert fast.cofired().sum() > 0 and fast._get()[1].sum() == 0  # it fired, nothing counted
    fast.inject(stroke("forward"))
    fast.run(400)
    use = fast._get()[1]
    assert use.sum() > 0
    fast.run(2000)
    assert np.array_equal(use, fast._get()[1])


def test_the_ledger_adds_up_to_the_weight() -> None:
    fast = FastLive(FieldPhysics(), 77, UsePlasticity(UseRule(idle=0.1)), 3000)
    fast.inject(stroke("forward"))
    fast.run(3000)
    grown, faded, given = fast.ledger()
    np.testing.assert_allclose(1 + grown - faded - given, fast.rel(), atol=1e-9)
    assert min(grown.sum(), faded.sum(), given.sum()) > 0


def test_growth_while_idle_can_be_blocked_for_chosen_connections() -> None:
    fast = FastLive(FieldPhysics(), 77, UsePlasticity(UseRule(idle=0.1)), 2000)
    block = np.zeros(len(fast.w0))
    block[::2] = 1.0
    fast.set_idle_growth(block)
    fast.run(2000)
    grown = fast.ledger()[0]
    assert grown[1::2].sum() == 0 and grown[::2].sum() > 0


def test_refill_lifts_a_quiet_unit_to_its_budget_and_keeps_the_ratios() -> None:
    live, mech = _pair(UseRule(tau_ms=np.inf, refill_ms=200.0, refill_hz=4.0))
    quiet, busy = [u for u, rows in mech.incoming.items() if len(rows) >= 4][:2]
    for u in (quiet, busy):
        for k, i in enumerate(mech.incoming[u]):
            mech.edges[i].weight = mech.w0[i] * (0.8 if k == 0 else 0.4)
    mech.rate[busy] = 1e9
    live.run(3000)  # nothing fires
    rel = {u: [mech.edges[i].weight / mech.w0[i] for i in mech.incoming[u]] for u in (quiet, busy)}
    assert sum(mech.edges[i].weight for i in mech.incoming[quiet]) == pytest.approx(
        mech.budget[quiet], rel=1e-3
    )
    assert rel[quiet][0] / rel[quiet][1] == pytest.approx(2.0)
    assert rel[busy] == pytest.approx([0.8] + [0.4] * (len(rel[busy]) - 1))


def test_unused_connections_leave_out_those_both_places_use() -> None:
    left, right = (place_edges(p, 3.0, 71) for p in ("left", "right"))
    unused = blocked("left", "unused", 3.0, 71)
    assert (left & right).any() and not (unused & (left | right)).any()
    assert (unused | left | right).all()
    assert (unused == blocked("right", "unused", 3.0, 71)).all()


def test_fading_can_be_stopped_for_chosen_connections() -> None:
    fast = FastLive(FieldPhysics(), 77, UsePlasticity(UseRule(idle=0.0)), 2000)
    keep = np.ones(len(fast.w0))
    keep[::2] = 0.0
    fast.set_fading(keep)
    fast.run(2000)
    faded = fast.ledger()[1]
    assert faded[::2].sum() == 0 and faded[1::2].min() > 0


def test_the_way_back_grows_less_the_more_the_way_there_was_used() -> None:
    _, mech = _pair(UseRule(tau_ms=np.inf, hold=0.0, rival=1.0))
    there = next(i for i, o in enumerate(mech.back) if o is not None)
    back = mech.back[there]
    assert back is not None and mech.back[back] == there
    assert mech.keys[back] == mech.keys[there][::-1]
    mech.use[there], mech.use[back] = 9.0, 0.0
    for i in (there, back):
        mech.budget[mech.keys[i][1]] = 1e9  # no ceiling, so only the growth shows
        source, target = mech.keys[i]
        mech.last = dict.fromkeys(mech.last)
        mech.last[source] = 5.0
        mech._co_fire(10.0, target, 1.0, 1.0)
    assert mech.edges[there].weight == pytest.approx(1.1 * mech.w0[there])
    assert mech.edges[back].weight == pytest.approx((1 + 0.1 / 11) * mech.w0[back])
    assert mech.use[there] == 10.0 and mech.use[back] == pytest.approx(1 / 11)
