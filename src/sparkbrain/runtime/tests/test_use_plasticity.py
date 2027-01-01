"""The use-dependent rule in the runtime: same as the experiment's, and a switch."""

from __future__ import annotations

import importlib.util
import io
import json
import sys
from dataclasses import asdict, replace
from pathlib import Path
from types import ModuleType

import pytest

np = pytest.importorskip("numpy")  # optional "learned" extra, not in .[dev]

from sparkbrain.runtime import (  # noqa: E402
    RECOMMENDED,
    AppliedInput,
    LiveField,
    Stimulus,
    SurpriseBirth,
    UsePlasticity,
    UseRule,
    poke,
    replay,
    stroke,
)
from sparkbrain.runtime.__main__ import main  # noqa: E402
from sparkbrain.runtime.use import _from_json  # noqa: E402

RULE = Path(__file__).resolve().parents[4] / "research/use-dependent-forgetting/code/rule.py"


def _research_rule() -> ModuleType:
    spec = importlib.util.spec_from_file_location("use_dependent_forgetting_rule", RULE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look their module up
    spec.loader.exec_module(module)
    return module


def _life(live: LiveField) -> None:
    live.run(200)
    live.inject(stroke("forward"))
    live.run(400)
    live.inject(poke([2, 3]))
    live.run(300)


@pytest.mark.parametrize("idle", [1.0, 0.03])
def test_same_as_the_experiments_rule(idle: float) -> None:
    ref = _research_rule()
    a = LiveField(noise_seed=6, mechanisms=[ref.UsePlasticity(ref.UseRule(idle=idle))])
    b = LiveField(noise_seed=6, mechanisms=[UsePlasticity(UseRule(idle=idle))])
    _life(a)
    _life(b)
    assert a.field.state_hash() == b.field.state_hash()
    assert a.mechanisms[0].use == b.mechanisms[0].use
    assert sum(b.mechanisms[0].use) > 0


@pytest.mark.parametrize(("idle", "forget"), [(0.03, 1.0), (0.01, 0.25)])
def test_counting_only_use_during_input_is_the_experiments_rule(idle: float, forget: float) -> None:
    ref = _research_rule()
    old = ref.UseRule(idle=idle, tau_ms=5000.0 / forget, idle_use=0.0)
    a = LiveField(noise_seed=6, mechanisms=[ref.UsePlasticity(old)])
    new = UseRule(idle=idle, forget=forget, count="input")
    b = LiveField(noise_seed=6, mechanisms=[UsePlasticity(new)])
    _life(a)
    _life(b)
    assert a.field.state_hash() == b.field.state_hash()
    assert a.mechanisms[0].use == b.mechanisms[0].use
    assert sum(b.mechanisms[0].use) > 0


@pytest.mark.parametrize(("refill", "refill_ms"), [(4.0, 1000.0), (12.0, 100.0)])
def test_refill_is_the_experiments_rule(refill: float, refill_ms: float) -> None:
    ref = _research_rule()
    old = ref.UseRule(
        idle=0.01, tau_ms=10_000.0, idle_use=0.0, refill_hz=refill, refill_ms=refill_ms
    )
    a = LiveField(noise_seed=6, mechanisms=[ref.UsePlasticity(old)])
    new = UseRule(idle=0.01, forget=0.5, count="input", refill=refill, refill_ms=refill_ms)
    b = LiveField(noise_seed=6, mechanisms=[UsePlasticity(new)])
    c = LiveField(noise_seed=6, mechanisms=[UsePlasticity(replace(new, refill=0.0))])
    for live in (a, b, c):
        _life(live)
    assert a.field.state_hash() == b.field.state_hash() != c.field.state_hash()
    assert a.mechanisms[0].use == b.mechanisms[0].use
    assert a.mechanisms[0].rate == b.mechanisms[0].rate


def test_no_refill_is_the_default() -> None:
    def run(rule: UseRule | None) -> str:
        live = LiveField(noise_seed=6, mechanisms=[UsePlasticity(rule)])
        _life(live)
        return live.field.state_hash()

    assert UseRule().refill == 0.0
    assert run(None) == run(UseRule(refill=0.0)) != run(UseRule(refill=4.0))


def test_refill_can_be_switched_while_running() -> None:
    mech = UsePlasticity(UseRule(eta=0.0, hold=0.0, tau_ms=500.0))  # only fading, all alike
    live = LiveField(noise_seed=2, mechanisms=[mech])
    start = np.array(mech.w0)
    live.run(500)
    faded = mech.weights()
    assert faded / start == pytest.approx(np.full(len(start), np.exp(-1.0)))
    mech.forget = 0  # from here on nothing fades, so what comes back is the refill
    mech.edges[mech.incoming[mech.keys[0][1]][0]].weight *= 2.0  # one input ahead of the others
    before = mech.weights()
    live.run(200)
    assert mech.weights().tolist() == before.tolist()
    mech.refill = 1000.0  # every unit counts as quiet
    live.run(3000)
    after = mech.weights()
    for unit, rows in mech.incoming.items():
        if rows:
            ratio = after[rows] / before[rows]
            assert ratio == pytest.approx(np.full(len(rows), ratio[0]))  # inputs keep their ratios
            assert 0.9 * mech.budget[unit] < after[rows].sum() <= mech.budget[unit] + 1e-9
    mech.refill = 0
    live.run(200)
    assert mech.weights().tolist() == after.tolist()
    for bad in (-1, float("inf"), float("nan")):
        with pytest.raises(ValueError):
            mech.refill = bad
    assert mech.refill == 0.0
    with pytest.raises(ValueError):
        UseRule(refill_ms=0.0)


def test_a_unit_that_fires_enough_is_not_refilled() -> None:
    mech = UsePlasticity(UseRule(eta=0.0, forget=0.0, refill=4.0))
    live = LiveField(noise_seed=2, mechanisms=[mech])
    units = [u for u, rows in mech.incoming.items() if rows]
    for e in mech.edges:
        e.weight *= 0.5
    mech.rate = {u: (100.0 if u in units[::2] else 0.0) for u in mech.rate}
    before = mech.weights()
    live.run(100)
    grown = mech.weights() > before
    for k, unit in enumerate(units):
        assert grown[mech.incoming[unit]].tolist() == [k % 2 == 1] * len(mech.incoming[unit])


def test_a_units_rate_is_followed_also_while_learning_is_off() -> None:
    a = UsePlasticity(gate="off")
    live = LiveField(noise_seed=2, mechanisms=[a])
    live.inject(stroke("forward"))
    live.run(1000)
    counts = live.recent_unit_counts(1000)
    assert counts.max() > 1
    for u, rate in a.rate.items():  # about counts / 10 s, a little less for the older ones
        assert 0.9 * counts[u] / 10 <= rate <= counts[u] / 10 + 1e-12


def test_count_all_is_the_default() -> None:
    def run(rule: UseRule | None) -> str:
        live = LiveField(noise_seed=6, mechanisms=[UsePlasticity(rule)])
        _life(live)
        return live.field.state_hash()

    assert UseRule().count == "all"
    assert run(None) == run(UseRule(count="all")) != run(UseRule(count="input"))


def test_count_can_be_switched_while_running() -> None:
    mech = UsePlasticity(UseRule(count="input"))
    live = LiveField(noise_seed=2, mechanisms=[mech])
    live.run(400)
    assert sum(mech.use) == 0  # no input yet: weights move, but nothing earns staying power
    assert mech.weights().tolist() != mech.w0
    live.inject(stroke("forward"))
    live.run(200)
    during = sum(mech.use)
    assert during == int(during) > 0  # whole co-firings only, no idle share
    live.run(400)
    settled = sum(mech.use)
    live.run(200)
    assert sum(mech.use) == settled >= during
    mech.count = "all"
    live.run(600)  # long enough for the field's own firing, which comes and goes
    more = sum(mech.use)
    assert more > settled
    mech.count = "input"
    before = live.total_spikes
    live.run(600)
    assert live.total_spikes > before
    assert sum(mech.use) == more  # what was earned before the switch is kept
    for bad in ("none", "", None, 1):
        with pytest.raises(ValueError):
            mech.count = bad  # type: ignore[assignment]
    assert mech.count == "input"


def test_learning_is_weaker_not_stopped_while_no_input_arrives() -> None:
    def gained(idle: float) -> float:
        mech = UsePlasticity(UseRule(idle=idle, hold=0.0, tau_ms=float("inf"), eta=0.0))
        live = LiveField(noise_seed=2, mechanisms=[mech])  # eta 0: same firing in both
        live.run(400)
        return sum(mech.use)

    assert UseRule().idle == 0.03
    assert 0 < gained(0.03) == pytest.approx(0.03 * gained(1.0))


def test_idle_can_be_switched_while_running() -> None:
    mech = UsePlasticity()
    live = LiveField(noise_seed=2, mechanisms=[mech])
    live.run(300)
    before = sum(mech.use)
    mech.idle = 1.0
    live.run(300)
    assert sum(mech.use) - before > 5 * before > 0
    for bad in (-0.1, 1.5, float("nan")):
        with pytest.raises(ValueError):
            mech.idle = bad
    with pytest.raises(ValueError):
        mech.gate = "input"
    assert mech.idle == 1.0 and mech.gate == "on"


def test_gate_off_freezes_growth_and_forgetting() -> None:
    mech = UsePlasticity(gate="off")
    live = LiveField(noise_seed=2, mechanisms=[mech])
    _life(live)
    assert mech.weights().tolist() == mech.w0 and sum(mech.use) == 0


def test_snapshot_keeps_the_switch_and_continues_exactly() -> None:
    a = LiveField(noise_seed=4, mechanisms=[UsePlasticity()])
    a.inject(stroke("forward"))
    a.run(230)
    a.mechanisms[0].idle = 0.5
    snap = json.loads(json.dumps(a.state_dict()))
    b = LiveField.from_state_dict(snap, mechanisms=[UsePlasticity()])
    assert b.mechanisms[0].idle == 0.5
    a.run(200)
    b.run(200)
    assert a.field.state_hash() == b.field.state_hash()
    assert a.mechanisms[0].use == b.mechanisms[0].use


def test_command_line_switch(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    snap = tmp_path / "s.json"
    typed = f"f\nidle 1\nidle 7\nlearn input\nlearn off\nsave {snap}\nq\n"
    monkeypatch.setattr(sys, "stdin", io.StringIO(typed))
    assert main(["--speed", "0", "--learn", "use", "--report-every", "0"]) == 0
    out = capsys.readouterr().out
    assert "idle = 1.0" in out and "? idle must be" in out and "? gate must be" in out
    kept = json.loads(snap.read_text(encoding="utf-8"))["mechanisms"]["use_dependent"]
    assert kept["rule"]["idle"] == 1.0 and kept["gate"] == "off"
    with pytest.raises(SystemExit):
        main(["--idle", "0.1"])


def test_a_kept_snapshot_does_not_change_while_the_field_runs_on() -> None:
    live = LiveField(noise_seed=5, mechanisms=[UsePlasticity()])
    live.inject(stroke("forward"))
    live.run(300)
    kept = live.state_dict()
    before = json.dumps(kept)
    live.inject(stroke("forward"))
    live.run(300)
    assert json.dumps(kept) == before


def test_forget_1_is_the_default_and_a_quarter_is_a_4_times_longer_time_constant() -> None:
    def run(rule: UseRule | None) -> str:
        live = LiveField(noise_seed=6, mechanisms=[UsePlasticity(rule)])
        _life(live)
        return live.field.state_hash()

    default = run(None)
    assert run(UseRule(forget=1.0)) == default
    slower = run(UseRule(forget=0.25))
    assert slower == run(UseRule(tau_ms=20_000.0)) != default


def test_forget_can_be_switched_while_running() -> None:
    mech = UsePlasticity(UseRule(eta=0.0))  # no growth: only forgetting moves the weights
    live = LiveField(noise_seed=2, mechanisms=[mech])

    def log_loss(ms: float) -> float:  # of the never-used connections, so use plays no part
        before = mech.weights()
        live.run(ms)
        never = np.array(mech.use) == 0
        return float(-np.log(mech.weights()[never] / before[never]).mean())

    assert log_loss(500) == pytest.approx(500 / 5000)
    mech.forget = 0.25
    assert log_loss(500) == pytest.approx(500 / 20_000)
    mech.forget = 0
    assert log_loss(500) == 0
    mech.forget = 1
    assert log_loss(500) == pytest.approx(500 / 5000)
    for bad in (-0.1, float("inf"), float("nan")):
        with pytest.raises(ValueError):
            mech.forget = bad
    assert mech.forget == 1.0


def _switched_life(live: LiveField, mech: UsePlasticity) -> None:
    live.inject(stroke("forward"))
    live.run(130)
    mech.forget = 0.25
    live.run(90)
    mech.idle = 0.5
    live.inject(poke([2, 3]))
    mech.gate = "off"
    live.run(70)
    mech.gate = "on"
    mech.forget = 0
    live.run(110)


def test_snapshot_keeps_forget_and_replay_makes_the_same_switches() -> None:
    a_mech = UsePlasticity(UseRule(forget=2.0))
    a = LiveField(noise_seed=4, mechanisms=[a_mech])
    _switched_life(a, a_mech)
    snap = json.loads(json.dumps(a.state_dict()))

    b_mech = UsePlasticity()
    b = LiveField.from_state_dict(snap, mechanisms=[b_mech])  # save and go on
    assert b_mech.rule == a_mech.rule and b_mech.settings_log == a_mech.settings_log
    for live, mech in ((a, a_mech), (b, b_mech)):
        live.run(60)
        mech.forget = 0.5
        live.run(100)
    assert a.field.state_hash() == b.field.state_hash() and a_mech.use == b_mech.use

    c_mech = UsePlasticity.from_settings(json.loads(json.dumps(b_mech.settings_log)))
    c = replay(b.physics, b.input_log, b.t, noise_seed=4, mechanisms=[c_mech])
    assert c.field.state_hash() == a.field.state_hash() and c_mech.use == a_mech.use
    assert c_mech.settings_log == a_mech.settings_log
    assert [row["t_ms"] for row in c_mech.settings_log] == [0, 130, 220, 220, 290, 290, 460]


def test_snapshot_and_replay_keep_what_counts_as_use() -> None:
    a_mech = UsePlasticity(UseRule(count="input"))
    a = LiveField(noise_seed=4, mechanisms=[a_mech])
    a.inject(stroke("forward"))
    a.run(250)
    a_mech.count = "all"
    a.run(150)
    a_mech.count = "input"
    a.run(50)
    snap = json.loads(json.dumps(a.state_dict()))
    b_mech = UsePlasticity()
    b = LiveField.from_state_dict(snap, mechanisms=[b_mech])
    assert b_mech.count == "input" and b_mech.settings_log == a_mech.settings_log
    for live in (a, b):
        live.inject(poke([2, 3]))
        live.run(250)
    assert a.field.state_hash() == b.field.state_hash() and a_mech.use == b_mech.use

    c_mech = UsePlasticity.from_settings(json.loads(json.dumps(a_mech.settings_log)))
    c = replay(a.physics, a.input_log, a.t, noise_seed=4, mechanisms=[c_mech])
    assert c.field.state_hash() == a.field.state_hash() and c_mech.use == a_mech.use
    assert [row["count"] for row in c_mech.settings_log] == ["input", "all", "input"]


def test_replay_keeps_the_order_of_a_switch_and_an_input_at_the_same_time() -> None:
    def life(switch_first: bool) -> tuple[LiveField, UsePlasticity]:
        mech = UsePlasticity()
        live = LiveField(noise_seed=4, mechanisms=[mech])
        live.run(100)
        if not switch_first:
            live.inject(stroke("forward"))
        mech.rule = replace(mech.rule, input_tail_ms=1000.0)  # used when an input arrives
        if switch_first:
            live.inject(stroke("forward"))
        live.run(400)
        return live, mech

    hashes = set()
    for switch_first in (True, False):
        live, mech = life(switch_first)
        again = replay(
            live.physics,
            live.input_log,
            live.t,
            noise_seed=4,
            mechanisms=[UsePlasticity.from_settings(mech.settings_log)],
        )
        assert again.field.state_hash() == live.field.state_hash()
        hashes.add(live.field.state_hash())
    assert len(hashes) == 2


def test_a_replay_can_itself_be_saved_and_continued() -> None:
    a_mech = UsePlasticity()
    a = LiveField(noise_seed=4, mechanisms=[a_mech])
    _switched_life(a, a_mech)
    half_mech = UsePlasticity.from_settings(a_mech.settings_log)
    half = replay(a.physics, a.input_log[:1], 200.0, noise_seed=4, mechanisms=[half_mech])
    snap = json.loads(json.dumps(half.state_dict()))
    b = LiveField.from_state_dict(snap, mechanisms=[UsePlasticity()])
    b.run(20)
    b.inject(a.input_log[1].stimulus)
    b.run(a.t - b.t)
    assert b.field.state_hash() == a.field.state_hash()


def test_snapshots_from_before_the_forget_setting_still_load() -> None:
    a = LiveField(noise_seed=4, mechanisms=[UsePlasticity()])
    a.inject(stroke("forward"))
    a.run(230)
    snap = json.loads(json.dumps(a.state_dict()))
    old = snap["mechanisms"]["use_dependent"]
    del old["rule"]["forget"], old["settings_log"], old["planned"], old["inputs"]
    mech = UsePlasticity()
    b = LiveField.from_state_dict(snap, mechanisms=[mech])
    assert mech.forget == 1.0
    a.run(200)
    b.run(200)
    assert a.field.state_hash() == b.field.state_hash()
    with pytest.raises(ValueError):  # what was switched before the snapshot is not known
        UsePlasticity.from_settings(mech.settings_log)


def test_snapshots_and_logs_from_before_the_count_setting_still_work() -> None:
    a_mech = UsePlasticity()
    a = LiveField(noise_seed=4, mechanisms=[a_mech])
    a.inject(stroke("forward"))
    a.run(230)
    snap = json.loads(json.dumps(a.state_dict()))
    old = snap["mechanisms"]["use_dependent"]
    del old["rule"]["count"], old["settings_log"][0]["count"]
    b_mech = UsePlasticity(UseRule(count="input"))  # the snapshot decides
    b = LiveField.from_state_dict(snap, mechanisms=[b_mech])
    assert b_mech.count == "all"
    a.run(200)
    b.run(200)
    assert a.field.state_hash() == b.field.state_hash()
    c_mech = UsePlasticity.from_settings(old["settings_log"])
    c = replay(a.physics, a.input_log, a.t, noise_seed=4, mechanisms=[c_mech])
    assert c.field.state_hash() == a.field.state_hash()


def test_snapshot_and_replay_keep_the_refill() -> None:
    a_mech = UsePlasticity(UseRule(tau_ms=500.0))
    a = LiveField(noise_seed=4, mechanisms=[a_mech])
    a.inject(stroke("forward"))
    a.run(230)
    a_mech.refill = 8
    a.run(180)
    snap = json.loads(json.dumps(a.state_dict()))
    b_mech = UsePlasticity()
    b = LiveField.from_state_dict(snap, mechanisms=[b_mech])
    assert b_mech.refill == 8.0 and b_mech.rate == a_mech.rate
    for live, mech in ((a, a_mech), (b, b_mech)):
        live.inject(poke([2, 3]))
        live.run(170)
        mech.refill = 0
        live.run(60)
    assert a.field.state_hash() == b.field.state_hash() and a_mech.use == b_mech.use

    c_mech = UsePlasticity.from_settings(json.loads(json.dumps(b_mech.settings_log)))
    c = replay(a.physics, a.input_log, a.t, noise_seed=4, mechanisms=[c_mech])
    assert c.field.state_hash() == a.field.state_hash() and c_mech.rate == a_mech.rate
    assert [row["refill"] for row in c_mech.settings_log] == [0.0, 8.0, 0.0]


def test_snapshots_and_logs_from_before_the_refill_setting_still_work() -> None:
    a_mech = UsePlasticity()
    a = LiveField(noise_seed=4, mechanisms=[a_mech])
    a.inject(stroke("forward"))
    a.run(2000)
    snap = json.loads(json.dumps(a.state_dict()))
    old = snap["mechanisms"]["use_dependent"]
    del old["rate"], old["rate_ms"]
    for row in (old["rule"], old["settings_log"][0]):
        del row["refill"], row["refill_ms"]
    b_mech = UsePlasticity(UseRule(refill=4.0))  # the snapshot decides
    b = LiveField.from_state_dict(snap, mechanisms=[b_mech])
    assert b_mech.refill == 0.0
    # how often each unit fired is not known: all start at the field's average so far
    average = a.total_spikes / a.physics.n_units / 2.0
    assert average > 0
    assert b_mech.rate == pytest.approx(dict.fromkeys(a_mech.rate, average))
    a.run(200)
    b.run(200)
    assert a.field.state_hash() == b.field.state_hash()
    c_mech = UsePlasticity.from_settings(old["settings_log"])
    c = replay(a.physics, a.input_log, a.t, noise_seed=4, mechanisms=[c_mech])
    assert c.field.state_hash() == a.field.state_hash()


GROWING = replace(RECOMMENDED, grow=3, grow_need=3.0)  # soon enough for a test


def _touch_in_order(live: LiveField, times: int) -> None:
    """Left, then middle, then right."""
    for _ in range(times):
        places = ((0.0, 0), (40.0, 6), (80.0, 12))
        live.inject([(at, r, 1.2) for at, first in places for r in range(first, first + 4)])
        live.run(300)


def test_own_firing_slows_fading_and_nothing_else() -> None:
    lives = []
    for own in (0.0, 0.1):
        mech = UsePlasticity(replace(RECOMMENDED, own=own))
        live = LiveField(noise_seed=6, mechanisms=[mech])
        live.run(1000)  # no input: ``use`` counts nothing
        lives.append(mech)
        assert mech.use == [0.0] * len(mech.keys)
    without, with_ = lives
    assert set(without.own_use) == {0.0} and sum(with_.own_use) > 0
    # fading: slower in proportion to 1 + own_use
    i = int(np.argmax(with_.own_use))
    before = with_.edges[i].weight = without.edges[i].weight = 0.5
    for mech in lives:
        mech._rule = replace(mech.rule, refill=0.0)
        mech._fade(50.0)
    tau = 10_000.0
    slow = np.exp(-50.0 / (tau * (1.0 + with_.own_use[i])))
    assert without.edges[i].weight == pytest.approx(before * np.exp(-50.0 / tau))
    assert with_.edges[i].weight == pytest.approx(before * slow)
    # giving way: the same whatever ``own_use`` is
    rows = with_.incoming[with_.keys[i][1]]
    for mech in lives:
        for j in rows:
            mech.edges[j].weight = 1.0 + 0.1 * j
        mech._keep_budget(rows, 1.0)
    assert [with_.edges[j].weight for j in rows] == [without.edges[j].weight for j in rows]


def test_own_does_not_count_while_input_arrives() -> None:
    mech = UsePlasticity(replace(RECOMMENDED, own=0.1))
    live = LiveField(noise_seed=6, mechanisms=[mech])
    for _ in range(10):
        live.inject(stroke("forward"))
        live.run(100)
    assert sum(mech.use) > 0 and set(mech.own_use) == {0.0}


def test_connections_grow_between_units_that_fire_in_order() -> None:
    mech = UsePlasticity(GROWING)
    live = LiveField(noise_seed=6, mechanisms=[mech])
    there, total = set(live.field.connections), dict(mech.budget)
    _touch_in_order(live, 10)
    new = mech.grown()
    assert len(new) > 20 and len(set(new)) == len(new) and not there & set(new)
    assert set(live.field.connections) == there | set(new)
    assert all(live.field.units[s].excitatory and s != t for s, t in new)
    assert np.bincount([t for _, t in new]).max() == 3
    onward = sum(s % 16 < 5 and 5 <= t % 16 < 11 for s, t in new)
    back = sum(5 <= s % 16 < 11 and t % 16 < 5 for s, t in new)
    assert onward > back
    assert mech.budget == total  # the new ones share what the old ones had
    for unit, rows in mech.incoming.items():
        assert sum(mech.edges[i].weight for i in rows) <= max(total[unit], 0.0) + 0.663 * 3
    for s, t in new:
        edge = live.field.connections[s, t]
        assert edge in live.field.outgoing[s] and edge in live.field.incoming[t]


def test_growth_off_is_the_default_and_leaves_what_has_grown() -> None:
    assert (UseRule().grow, UseRule().own, RECOMMENDED.grow, RECOMMENDED.own) == (0, 0.0, 0, 0.0)
    mech = UsePlasticity(replace(GROWING, grow=0))
    live = LiveField(noise_seed=6, mechanisms=[mech])
    _touch_in_order(live, 5)
    assert not mech.grown() and not mech.counts.any()
    mech.grow = 3
    _touch_in_order(live, 6)
    new = mech.grown()
    assert new and mech.counts.any()
    mech.grow = 0
    _touch_in_order(live, 3)
    assert mech.grown() == new and not mech.counts.any()
    assert set(new) <= set(live.field.connections)
    for bad in (-1, 1.5, float("inf"), "x"):
        with pytest.raises(ValueError):
            mech.grow = bad
    for bad in (-0.1, 1.5):
        with pytest.raises(ValueError):
            mech.own = bad
    assert (mech.grow, mech.own) == (0, 0.0)


@pytest.mark.parametrize("sparks", [False, True])
def test_snapshot_and_replay_keep_growth_and_own_use(sparks: bool) -> None:
    def more() -> list:
        return [SurpriseBirth()] if sparks else []

    a_mech = UsePlasticity(replace(GROWING, grow=0))
    a = LiveField(noise_seed=4, mechanisms=[a_mech, *more()])
    _touch_in_order(a, 1)
    a_mech.grow = 3
    a_mech.own = 0.1
    _touch_in_order(a, 6)
    snap = json.loads(json.dumps(a.state_dict()))
    b_mech = UsePlasticity()
    b = LiveField.from_state_dict(snap, mechanisms=[b_mech, *more()])
    assert b_mech.grown() == a_mech.grown() != [] and b_mech.own_use == a_mech.own_use
    assert json.loads(json.dumps(b.state_dict())) == snap
    for live, mech in ((a, a_mech), (b, b_mech)):
        live.run(400)
        _touch_in_order(live, 3)
        mech.grow = 0
        mech.own = 0
        live.run(200)
    assert len(a_mech.grown()) > len(snap["mechanisms"]["use_dependent"]["w0"]) - a_mech.at_start
    assert a.state_dict() == b.state_dict()

    c_mech = UsePlasticity.from_settings(json.loads(json.dumps(b_mech.settings_log)))
    c = replay(a.physics, a.input_log, a.t, noise_seed=4, mechanisms=[c_mech, *more()])
    assert c.field.state_hash() == a.field.state_hash() and c_mech.grown() == a_mech.grown()
    assert [row["grow"] for row in c_mech.settings_log if "grow" in row] == [0, 3, 0]


def test_snapshots_and_logs_from_before_growth_and_own_use_still_work() -> None:
    a_mech = UsePlasticity(RECOMMENDED)
    a = LiveField(noise_seed=4, mechanisms=[a_mech])
    a.inject(stroke("forward"))
    a.run(600)
    snap = json.loads(json.dumps(a.state_dict()))
    old = snap["mechanisms"]["use_dependent"]
    del old["own_use"], old["at_start"], old["counts"]
    for row in (old["rule"], old["settings_log"][0]):
        for name in ("own", "grow", "grow_reach_ms", "grow_need", "grow_weight"):
            del row[name]
    b_mech = UsePlasticity(GROWING)  # the snapshot decides
    b = LiveField.from_state_dict(snap, mechanisms=[b_mech])
    assert (b_mech.grow, b_mech.own, b_mech.grown()) == (0, 0.0, [])
    a.run(300)
    b.run(300)
    assert a.field.state_hash() == b.field.state_hash() and a_mech.use == b_mech.use
    c_mech = UsePlasticity.from_settings(old["settings_log"])
    c = replay(a.physics, a.input_log, a.t, noise_seed=4, mechanisms=[c_mech])
    assert c.field.state_hash() == a.field.state_hash()


def test_command_line_growth_and_own_use(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    first, second = tmp_path / "a.json", tmp_path / "b.json"

    def run(typed: str, *args: str) -> str:
        monkeypatch.setattr(sys, "stdin", io.StringIO(typed))
        full = ["--speed", "0", "--learn", "use", "--report-every", "0", *args]
        assert main(full) == 0
        return capsys.readouterr().out

    def kept(path: Path) -> dict:
        return json.loads(path.read_text(encoding="utf-8"))["mechanisms"]["use_dependent"]

    typed = f"f\ngrow 0\ngrow 1.5\ngrow 8\nown 0\nown 2\nown 0.1\nsave {first}\nq\n"
    out = run(typed, "--grow", "8", "--own", "0.1")
    assert "own 0.1, grow 8" in out and "grow = 0" in out and "grow = 8" in out
    assert "? grow must be" in out and "? own must be" in out and "own = 0.1" in out
    rule = kept(first)["rule"]
    assert rule == json.loads(json.dumps(asdict(RECOMMENDED) | {"use_tau_ms": None})) | {
        "grow": 8,
        "own": 0.1,
    }
    run(f"save {second}\nq\n", "--load", str(first))
    assert kept(second)["rule"] == rule  # kept without saying it again
    run(f"save {second}\nq\n", "--load", str(first), "--grow", "0", "--own", "0")
    assert kept(second)["rule"] == rule | {"grow": 0, "own": 0.0}
    for bad in (["--grow", "8"], ["--own", "0.1"], ["--learn", "use", "--grow", "-1"]):
        with pytest.raises(SystemExit):
            main(bad)


def test_command_line_refill(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    first, second = tmp_path / "a.json", tmp_path / "b.json"

    def run(typed: str, *args: str) -> str:
        monkeypatch.setattr(sys, "stdin", io.StringIO(typed))
        full = ["--speed", "0", "--learn", "use", "--report-every", "0", *args]
        assert main(full) == 0
        return capsys.readouterr().out

    def kept(path: Path) -> dict:
        return json.loads(path.read_text(encoding="utf-8"))["mechanisms"]["use_dependent"]

    start = ("--count", "input", "--idle", "0.01", "--forget", "0.5", "--refill", "4")
    out = run(f"f\nrefill 0\nrefill -1\nrefill x\nrefill 4\nsave {first}\nq\n", *start)
    assert "refill = 0.0" in out and "? refill must be" in out and "refill = 4.0" in out
    assert "? could not convert" in out
    rule = kept(first)["rule"]
    assert [rule[k] for k in ("count", "idle", "forget", "refill")] == ["input", 0.01, 0.5, 4.0]
    assert [r["refill"] for r in kept(first)["settings_log"]] == [4.0, 0.0, 4.0]
    run(f"save {second}\nq\n", "--load", str(first))
    assert kept(second)["rule"] == rule  # kept without saying it again
    run(f"save {second}\nq\n", "--load", str(first), "--refill", "0")
    assert kept(second)["rule"] == rule | {"refill": 0.0}
    for bad in (["--refill", "4"], ["--learn", "use", "--refill", "-1"]):
        with pytest.raises(SystemExit):
            main(bad)


def test_command_line_count(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    first, second = tmp_path / "a.json", tmp_path / "b.json"

    def run(typed: str, *args: str) -> str:
        monkeypatch.setattr(sys, "stdin", io.StringIO(typed))
        full = ["--speed", "0", "--learn", "use", "--report-every", "0", *args]
        assert main(full) == 0
        return capsys.readouterr().out

    def kept(path: Path) -> dict:
        return json.loads(path.read_text(encoding="utf-8"))["mechanisms"]["use_dependent"]

    start = ("--count", "input", "--idle", "0.01", "--forget", "0.25")
    out = run(f"f\ncount all\ncount some\ncount input\nsave {first}\nq\n", *start)
    assert "count = all" in out and "? count must be" in out and "count = input" in out
    rule = kept(first)["rule"]
    assert (rule["count"], rule["idle"], rule["forget"]) == ("input", 0.01, 0.25)
    assert [r["count"] for r in kept(first)["settings_log"]] == ["input", "all", "input"]
    run(f"save {second}\nq\n", "--load", str(first))
    assert kept(second)["rule"] == rule  # kept without saying it again
    run(f"save {second}\nq\n", "--load", str(first), "--count", "all")
    assert kept(second)["rule"] == rule | {"count": "all"}
    for bad in (["--count", "input"], ["--learn", "use", "--count", "some"]):
        with pytest.raises(SystemExit):
            main(bad)


def test_command_line_forget_save_load_and_log(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    first, second, log = (tmp_path / n for n in ("a.json", "b.json", "log.json"))

    def run(typed: str, *args: str) -> str:
        monkeypatch.setattr(sys, "stdin", io.StringIO(typed))
        full = ["--speed", "0", "--learn", "use", "--report-every", "0", *args]
        assert main(full) == 0
        return capsys.readouterr().out

    def rule(path: Path) -> dict:
        return json.loads(path.read_text(encoding="utf-8"))["mechanisms"]["use_dependent"]["rule"]

    out = run(f"f\nforget 0.25\nforget -1\nsave {first}\nq\n", "--forget", "0.5")
    assert "forget = 0.25" in out and "? forget must be" in out
    assert rule(first)["forget"] == 0.25
    run(f"save {second}\nq\n", "--load", str(first))
    assert rule(second)["forget"] == 0.25  # kept without saying it again
    run(f"b\npause\nsave {second}\nlog {log}\nq\n", "--load", str(first), "--forget", "2")
    assert rule(second)["forget"] == 2.0 and rule(second)["idle"] == 0.01

    snap = json.loads(second.read_text(encoding="utf-8"))
    settings = json.loads(Path(f"{log}.settings.json").read_text(encoding="utf-8"))
    assert settings[0]["forget"] == 0.5
    assert [row["forget"] for row in settings[1:]] == [0.25, 2.0]
    inputs = [
        AppliedInput(row["t_ms"], Stimulus.of(row["schedule"], row["label"]))
        for row in json.loads(log.read_text(encoding="utf-8"))
    ]
    again = replay(
        LiveField().physics,
        inputs,
        snap["t_ms"],
        mechanisms=[UsePlasticity.from_settings(settings)],
    )
    live = LiveField.from_state_dict(snap, mechanisms=[UsePlasticity()])
    assert again.field.state_hash() == live.field.state_hash()
    for bad in (["--forget", "0.5"], ["--learn", "use", "--forget", "-1"]):
        with pytest.raises(SystemExit):
            main(bad)


def _kept_rule(snap: dict) -> UseRule:
    return UseRule(**_from_json(snap["mechanisms"]["use_dependent"]["rule"]))


def test_command_line_learn_use_starts_with_the_recommended_set(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    four = ("--idle", "0.01", "--forget", "0.5", "--count", "input", "--refill", "4")
    old = ("--idle", "0.03", "--forget", "1", "--count", "all", "--refill", "0")
    use = ("--learn", "use")
    path = tmp_path / "s.json"

    def run(*args: str, typed: str = "") -> dict:
        monkeypatch.setattr(sys, "stdin", io.StringIO(f"{typed}save {path}\nq\n"))
        assert main(["--speed", "0", "--report-every", "0", *args]) == 0
        return json.loads(path.read_text(encoding="utf-8"))

    def rule(*args: str) -> UseRule:
        return _kept_rule(run(*args))

    assert UseRule(idle=0.01, forget=0.5, count="input", refill=4.0) == RECOMMENDED
    capsys.readouterr()
    assert rule(*use) == rule(*use, *four) == RECOMMENDED
    out = capsys.readouterr().out
    assert "learning: idle 0.01, forget 0.5, count input, refill 4, own 0, grow 0" in out
    assert rule(*use, *old) == UseRule()
    for flag, value in zip(old[::2], old[1::2], strict=True):  # one given replaces only itself
        name = flag[2:]
        kept = value if name == "count" else float(value)
        assert rule(*use, flag, value) == replace(RECOMMENDED, **{name: kept})
    assert run()["mechanisms"] == {}  # without --learn nothing learns, as before

    # births were tested with the earlier settings only, so they keep starting with those
    births = ("--birth", "surprise")
    assert rule(*use, *births) == UseRule()
    assert rule(*use, *births, "--forget", "0.25") == UseRule(forget=0.25)
    assert rule(*use, "--birth", "off") == RECOMMENDED
    switched = run(*use, "--birth", "off", typed="birth surprise\n")
    assert switched["mechanisms"]["surprise_birth"]["birth"] == "surprise"
    assert _kept_rule(switched) == RECOMMENDED  # the switch leaves it

    snap = tmp_path / "before.json"
    snap.write_text(json.dumps(run(*use, *old)), encoding="utf-8")
    assert rule(*use, "--load", str(snap)) == UseRule()  # a snapshot keeps its own settings
    assert rule(*use, "--load", str(snap), "--refill", "4") == UseRule(refill=4.0)


def test_recommended_from_the_command_line_fires_like_the_rule(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    path = tmp_path / "s.json"
    monkeypatch.setattr(sys, "stdin", io.StringIO(f"f\nsave {path}\nq\n"))
    assert main(["--speed", "0", "--report-every", "0", "--learn", "use"]) == 0
    snap = json.loads(path.read_text(encoding="utf-8"))
    inputs = [
        AppliedInput(row["t_ms"], Stimulus.of(row["schedule"], row["label"]))
        for row in snap["input_log"]
    ]
    mech = UsePlasticity(UseRule(idle=0.01, forget=0.5, count="input", refill=4.0))
    again = replay(LiveField().physics, inputs, snap["t_ms"], mechanisms=[mech])
    again.run(500)
    live = LiveField.from_state_dict(snap, mechanisms=[UsePlasticity()])
    live.run(500)
    assert again.field.state_hash() == live.field.state_hash()
