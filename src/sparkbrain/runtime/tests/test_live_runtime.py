"""sparkbrain.runtime: the field keeps running and input can cut in at any time.

Kept next to the code rather than in the legacy ``tests/`` folder (AGENTS.md: no new files
there); pyproject's ``testpaths`` includes this folder so CI runs it.
"""

from __future__ import annotations

import json
import sys
import threading
import time
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")  # optional "learned" extra, not in .[dev]

from sparkbrain.runtime import (  # noqa: E402
    CoFiringPlasticity,
    CoFiringRule,
    FieldPhysics,
    LiveField,
    LiveLoop,
    poke,
    replay,
    stroke,
)

ROOT = Path(__file__).resolve().parents[4]
for p in (ROOT / "scripts", ROOT / "research" / "firing-and-wiring" / "code"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import exploratory_reverberation as er  # noqa: E402


def _er_physics(p: FieldPhysics) -> er.Physics:
    return er.Physics(
        exc_gain=p.exc_gain,
        fatigue_increment=p.fatigue_increment,
        fatigue_tau_ms=p.fatigue_tau_ms,
        inhibition=p.inhibition,
        noise_rate_hz=p.noise_rate_hz,
        noise_current=p.noise_current,
        homeo_eta=p.homeo_eta,
        homeo_target_hz=p.homeo_target_hz,
        homeo_period_ms=p.homeo_period_ms,
        homeo_min=p.homeo_min,
        homeo_max=p.homeo_max,
    )


@pytest.mark.parametrize(
    "physics",
    [FieldPhysics(), FieldPhysics(exc_gain=3.5), FieldPhysics(exc_gain=1.0, inhibition=0.0)],
)
def test_same_spikes_as_the_reverberation_runner(physics: FieldPhysics) -> None:
    live = LiveField(physics, noise_seed=1007)
    ref = er.Runner(_er_physics(physics), noise_seed=1007)
    a = [live.run(300)]
    b = [ref.run(300)]
    live.inject(stroke("forward"))
    ref.stimulate(er.stroke("forward"))
    a.append(live.run(250))
    b.append(ref.run(250))
    assert all(np.array_equal(x, y) for x, y in zip(a, b, strict=True))
    assert live.field.state_hash() == ref.field.state_hash()
    assert sum(x.sum() for x in a) > 0


def test_state_carries_over_time() -> None:
    """The same probe gives a different response depending on what came before."""
    base = LiveField(noise_seed=3)
    base.run(200)
    snap = base.state_dict()
    quiet = LiveField.from_state_dict(snap)
    stroked = LiveField.from_state_dict(snap)
    stroked.inject(stroke("forward"))
    quiet.run(100)
    stroked.run(100)
    quiet.inject(poke([6, 7, 8, 9]))
    stroked.inject(poke([6, 7, 8, 9]))
    assert not np.array_equal(quiet.run(50), stroked.run(50))


def test_snapshot_round_trip_through_json_continues_exactly() -> None:
    a = LiveField(noise_seed=5)
    a.run(250)
    a.inject(stroke("backward"), "b")
    a.run(37)
    b = LiveField.from_state_dict(json.loads(json.dumps(a.state_dict())))
    assert b.t == a.t and b.input_log == a.input_log
    for live in (a, b):
        live.inject(poke([2, 3]))
    assert np.array_equal(a.run(300), b.run(300))
    assert a.field.state_hash() == b.field.state_hash()


def test_replay_from_input_log() -> None:
    live = LiveField(noise_seed=9)
    live.run(120)
    live.inject(stroke("forward"), "f")
    live.run(45)  # cut in while the stroke is still going
    live.inject(poke([0, 15]), "p")
    live.run(200)
    again = replay(live.physics, live.input_log, live.t, noise_seed=9)
    assert again.field.state_hash() == live.field.state_hash()
    assert again.total_spikes == live.total_spikes


def test_activity_record_is_bounded() -> None:
    live = LiveField(noise_seed=1, keep_activity_ms=100)
    live.run(400)
    assert len(live.activity.per_ms) == 100
    assert all(t >= live.t - 100 for t, _ in live.activity.spikes)
    assert live.population_rate_hz(100) > 0


def test_injection_is_validated() -> None:
    live = LiveField()
    with pytest.raises(ValueError):
        live.inject([(0.0, 16, 1.0)])
    with pytest.raises(ValueError):
        live.inject([(-1.0, 0, 1.0)])
    with pytest.raises(ValueError):
        stroke("sideways")


# --- plasticity -------------------------------------------------------------


@pytest.mark.parametrize("scaled,eta", [(True, 0.1), (False, 0.03)])
def test_co_firing_rule_matches_firing_and_wiring_learner(scaled: bool, eta: float) -> None:
    fw = pytest.importorskip("run", reason="research/firing-and-wiring/code/run.py")
    physics = FieldPhysics()
    ref = er.Runner(_er_physics(physics), noise_seed=1010)
    ref.run(200)
    learner = fw.Learner(ref, fw.Plasticity(eta=eta, scaled=scaled))
    live = LiveField(physics, noise_seed=1010)
    live.run(200)
    mech = CoFiringPlasticity(CoFiringRule(eta=eta, scaled=scaled), gate="on")
    live.add_mechanism(mech)
    ref.stimulate(er.stroke("forward"))
    live.inject(stroke("forward"))
    learner.run(er.STROKE_MS + 150, learn=True)
    live.run(er.STROKE_MS + 150)
    assert np.array_equal(learner.delta_w(), mech.delta_w(live))
    assert np.abs(mech.delta_w(live)).sum() > 0
    assert live.field.state_hash() == ref.field.state_hash()


def test_input_gate_learns_only_while_input_is_given() -> None:
    live = LiveField(noise_seed=2)
    mech = CoFiringPlasticity(gate="input")
    live.add_mechanism(mech)
    live.run(300)
    assert np.abs(mech.delta_w(live)).sum() == 0  # firing, but no input yet
    live.inject(stroke("forward"))
    live.run(stroke("forward")[-1][0] + 1)
    during = mech.delta_w(live).copy()
    assert np.abs(during).sum() > 0
    live.run(300)  # the echo goes on, learning does not
    assert np.array_equal(during, mech.delta_w(live))


def test_input_gate_works_without_the_input_log() -> None:
    live = LiveField(noise_seed=2, record_inputs=False)
    mech = CoFiringPlasticity(gate="input")
    live.add_mechanism(mech)
    live.run(300)
    live.inject(stroke("forward"))
    live.run(100)
    assert live.input_log == []
    assert np.abs(mech.delta_w(live)).sum() > 0


def test_plasticity_state_survives_snapshot() -> None:
    a = LiveField(noise_seed=4, mechanisms=[CoFiringPlasticity(gate="on")])
    a.inject(stroke("forward"))
    a.run(150)
    snap = json.loads(json.dumps(a.state_dict()))
    b = LiveField.from_state_dict(snap, mechanisms=[CoFiringPlasticity()])
    assert b.mechanisms[0].gate == "on"
    a.inject(stroke("backward"))
    b.inject(stroke("backward"))
    a.run(150)
    b.run(150)
    assert a.field.state_hash() == b.field.state_hash()
    with pytest.raises(ValueError):
        LiveField.from_state_dict(snap)  # mechanism missing


# --- background loop --------------------------------------------------------


def _wait(cond, timeout: float = 20.0) -> None:
    end = time.monotonic() + timeout
    while not cond():
        if time.monotonic() > end:
            raise AssertionError("timed out")
        time.sleep(0.005)


def test_loop_keeps_running_and_takes_input_from_other_threads() -> None:
    live = LiveField(noise_seed=11)
    loop = LiveLoop(live, speed=None)
    loop.start()
    try:
        _wait(lambda: loop.status().t_ms >= 100)
        threading.Thread(target=loop.inject, args=(stroke("forward"), "f")).start()
        _wait(lambda: loop.status().inputs_applied == 1)
        loop.inject(poke([7, 8]), "p")
        _wait(lambda: loop.status().inputs_applied == 2)
        loop.pause()
        t_paused = loop.status().t_ms
        time.sleep(0.1)
        assert loop.status().t_ms == t_paused
        loop.inject(stroke("backward"), "waits")
        time.sleep(0.05)
        assert loop.status().inputs_waiting == 1
        loop.resume()
        _wait(lambda: loop.status().inputs_applied == 3)
        _wait(lambda: loop.status().t_ms >= t_paused + 100)
        loop.pause()
        snap = loop.snapshot()
    finally:
        loop.stop()
    assert loop.error is None
    applied = [a.t_ms for a in live.input_log]
    assert applied == sorted(applied) and applied[-1] >= t_paused
    again = replay(live.physics, live.input_log, live.t, noise_seed=11)
    assert again.field.state_dict() == snap["field"]


def test_a_snapshot_holds_the_inputs_given_just_before_it() -> None:
    """An input waits for the next step. A snapshot taken before that step used to lack it."""
    loop = LiveLoop(LiveField(noise_seed=11), speed=None)
    loop.start()
    try:
        _wait(lambda: loop.status().t_ms >= 50)
        loop.pause()  # no step comes, so the inputs are surely still waiting
        loop.inject(stroke("forward"), "f")
        loop.inject(poke([7, 8]), "p")
        assert loop.status().inputs_waiting == 2
        snap = loop.snapshot()
        assert loop.status().inputs_waiting == 0
        assert loop.status().inputs_applied == 2
        t_saved = loop.status().t_ms
        loop.resume()
        _wait(lambda: loop.status().t_ms >= t_saved + 100)
        loop.pause()
        on = loop.snapshot()
    finally:
        loop.stop()
    assert loop.error is None
    assert [(a["t_ms"], a["label"]) for a in snap["input_log"]] == [(t_saved, "f"), (t_saved, "p")]
    again = LiveField.from_state_dict(json.loads(json.dumps(snap)))  # goes on as the loop did
    again.run(on["t_ms"] - t_saved)
    assert again.state_dict() == on


def test_a_refused_input_stops_the_loop_also_when_a_snapshot_finds_it() -> None:
    loop = LiveLoop(LiveField(noise_seed=11), speed=None)
    loop.start()
    loop.pause()
    loop.inject(poke([999]), "no such place")
    snap = loop.snapshot()
    assert snap["input_log"] == []
    loop.stop()
    assert isinstance(loop.error, ValueError) and "error" in loop.status().reason


def test_pause_and_status_get_in_at_full_speed() -> None:
    """The loop used to take the lock back at once: pause() could wait for seconds, and one
    more chunk could run after it had returned."""
    loop = LiveLoop(LiveField(noise_seed=11), speed=None)
    loop.start()
    waits = []
    try:
        for _ in range(20):
            start = time.monotonic()
            loop.pause()
            t = loop.status().t_ms
            waits.append(time.monotonic() - start)
            time.sleep(0.01)
            assert loop.status().t_ms == t
            loop.resume()
            time.sleep(0.005)
    finally:
        loop.stop()
    assert loop.error is None
    assert sorted(waits)[10] < 0.5  # a few ms; the median, for busy machines


def test_loop_paces_to_the_wall_clock() -> None:
    loop = LiveLoop(LiveField(noise_seed=1), speed=0.5)
    loop.start()
    time.sleep(0.4)
    t = loop.status().t_ms
    loop.stop()
    assert t <= 0.4 * 1000 * 0.5 + 40  # never ahead of the clock (one chunk of slack)


def test_inputs_do_not_speed_the_loop_up() -> None:
    loop = LiveLoop(LiveField(noise_seed=1), speed=0.5)
    loop.start()
    t0 = time.monotonic()
    while time.monotonic() - t0 < 0.4:
        loop.inject(poke([3]))
        time.sleep(0.001)
    wall = time.monotonic() - t0
    t = loop.status().t_ms
    loop.stop()
    assert t <= wall * 1000 * 0.5 + 40


def test_loop_pauses_on_runaway() -> None:
    live = LiveField(FieldPhysics(exc_gain=6.0, inhibition=0.0), noise_seed=1)
    loop = LiveLoop(live, speed=None)
    loop.start()
    try:
        loop.inject(stroke("forward"))
        _wait(lambda: loop.status().reason == "runaway")
        assert loop.status().paused
    finally:
        loop.stop()
