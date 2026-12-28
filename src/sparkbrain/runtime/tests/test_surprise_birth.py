"""Sparks born by surprise in the running field: when, for how long, and the switch.

That births, deaths, weights and every spike are those of the experiment is checked in
research/surprise-birth/code/test_grow.py (needs a C compiler, run by hand)."""

from __future__ import annotations

import io
import json
import sys
import time
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")  # optional "learned" extra, not in .[dev]

from sparkbrain.runtime import (  # noqa: E402
    AppliedInput,
    BirthRule,
    FieldPhysics,
    LiveField,
    LiveLoop,
    Stimulus,
    SurpriseBirth,
    UsePlasticity,
    UseRule,
    pair,
    poke,
    replay,
    stroke,
)
from sparkbrain.runtime.__main__ import main  # noqa: E402

# units that only do what they are told: no noise, no links that matter
STILL = FieldPhysics(noise_rate_hz=0.0, exc_gain=0.0, inhibition=0.0)
CUE, AFTER = (1, 2, 3), (9, 10, 11)


def _still(rule: BirthRule | None = None) -> tuple[LiveField, SurpriseBirth]:
    birth = SurpriseBirth(rule, birth="surprise")
    return LiveField(STILL, mechanisms=[birth]), birth


def _places(live: LiveField, ms: int) -> dict[int, float]:
    """Receptors that fire in the next ``ms``, with the time from now."""
    start, back = live.t, {u: r for r, u in enumerate(live.receptors)}
    return {back[u]: t - start for _ in range(ms) for t, u in live.step() if u in back}


def _spikes(live: LiveField, ms: int) -> list[tuple[float, int]]:
    return [s for _ in range(ms) for s in live.step()]


def test_what_nothing_announced_makes_one_spark_that_then_announces_it() -> None:
    live, birth = _still()
    live.inject(pair(CUE, AFTER))
    _places(live, 500)
    (spark,) = birth.sparks
    assert spark.source == [live.receptors[r] for r in CUE]
    assert spark.target == [live.receptors[r] for r in AFTER]
    assert spark.born_ms == 26.0 and spark.use == [0.0] * 3
    live.inject(pair(CUE, ()))
    fired = _places(live, 500)
    assert set(fired) == {*CUE, *AFTER}
    assert all(abs(fired[r] - 24.0) <= 2.0 for r in AFTER)
    live.inject(pair(CUE, AFTER))  # announced: no second one, and the first is kept
    _places(live, 500)
    assert birth.born == 1 and birth.sparks[0].use == [1.0] * 3
    assert birth.sparks[0].weight[0] > 0.97 * birth.rule.push


def test_part_of_the_cue_or_another_cue_does_not_fire_it() -> None:
    live, birth = _still()
    live.inject(pair(CUE, AFTER))
    _places(live, 500)
    for cue in ((1,), (1, 2), (1, 2, 7), (5, 6, 7)):
        live.inject(pair(cue, ()))
        assert set(_places(live, 500)) == set(cue)
        assert not birth.sparks[0].fired


def test_no_birth_without_something_before_or_too_soon_or_without_room() -> None:
    live, birth = _still(BirthRule(room=1))
    live.inject(poke(CUE, current=3.0))
    _places(live, 500)
    live.inject(pair((4,), AFTER))  # one place before
    _places(live, 500)
    live.inject(pair(CUE, AFTER, gap_ms=60.0))  # too long ago
    _places(live, 500)
    assert birth.born == 0
    live.inject(pair(CUE, AFTER))
    _places(live, 500)
    live.inject(pair((4, 5, 6), (13, 14, 15)))
    _places(live, 500)
    assert birth.born == len(birth.sparks) == 1  # no room for the second
    live, birth = _still()
    live.inject([*pair(CUE, AFTER), *((t + 48, r + 3, c) for t, r, c in pair(CUE, AFTER))])
    _places(live, 500)
    assert birth.born == 1  # the second one came within 100 ms


def test_a_spark_that_is_not_right_fades_and_is_gone() -> None:
    live, birth = _still(BirthRule(tau_ms=1000.0))
    live.inject(pair(CUE, AFTER))
    _places(live, 2000)
    assert birth.sparks[0].weight[0] == pytest.approx(3.0 * np.exp(-2.0), rel=0.06)
    _places(live, 1000)
    assert not birth.sparks and birth.born == 1
    live.inject(pair(CUE, ()))
    assert set(_places(live, 200)) == set(CUE)


@pytest.mark.parametrize("learn", [False, True])
def test_switched_off_the_field_does_what_it_does_without(learn: bool) -> None:
    def run(*more: SurpriseBirth) -> tuple[list, dict]:
        mechs = [UsePlasticity(UseRule(idle=0.1))] if learn else []
        live = LiveField(noise_seed=6, mechanisms=[*mechs, *more])
        seen = _spikes(live, 300)
        for schedule in (pair(CUE, AFTER), stroke("forward"), pair(CUE, AFTER)):
            live.inject(schedule)
            seen += _spikes(live, 400)
        state = live.state_dict()
        state["mechanisms"].pop(SurpriseBirth.name, None)
        return seen, state

    assert SurpriseBirth().birth == "off"
    assert run() == run(SurpriseBirth())
    assert run() != run(SurpriseBirth(birth="surprise"))


def _busy(noise_seed: int = 8) -> tuple[LiveField, SurpriseBirth]:
    birth = SurpriseBirth()
    learning = UsePlasticity(UseRule(idle=0.03, forget=0.25))
    live = LiveField(noise_seed=noise_seed, mechanisms=[learning, birth])
    _spikes(live, 200)
    live.inject(pair(CUE, AFTER))
    _spikes(live, 300)
    birth.birth = "surprise"  # the same moment as the input that follows
    live.inject(pair(CUE, AFTER))
    _spikes(live, 300)
    return live, birth


def test_births_can_be_switched_while_running() -> None:
    live, birth = _busy()
    assert birth.born == 1 and birth.sparks[0].born_ms == 526.0
    birth.birth = "off"
    live.inject(pair((4, 5, 6), (12, 13, 14)))
    _spikes(live, 300)
    assert birth.born == 1 and len(birth.sparks) == 1  # it lives on
    with pytest.raises(ValueError):
        birth.birth = "on"
    assert [(r["t_ms"], r["birth"]) for r in birth.settings_log] == [
        (0.0, "off"), (500.0, "surprise"), (800.0, "off"),
    ]  # fmt: skip


@pytest.mark.parametrize("wait", [1, 10, 25, 26, 40])  # also in the middle of a pair
def test_a_snapshot_continues_exactly(wait: int) -> None:
    live, birth = _busy()
    live.inject(pair(CUE, AFTER))
    live.inject(pair((4, 5, 6), (12, 13, 14)))
    _spikes(live, wait)
    text = json.dumps(live.state_dict(), allow_nan=False)
    again = SurpriseBirth()
    twin = LiveField.from_state_dict(json.loads(text), mechanisms=[UsePlasticity(), again])
    for one in (live, twin):
        one.inject(pair(CUE, ()))
    assert _spikes(live, 600) == _spikes(twin, 600)
    assert live.state_dict() == twin.state_dict()
    assert again.settings_log == birth.settings_log


def test_replay_makes_the_same_switches() -> None:
    live, birth = _busy()
    live.inject(pair(CUE, ()))
    birth.birth = "off"  # after an input of the same moment
    _spikes(live, 400)
    learning = live.mechanisms[0]
    again = replay(
        live.physics,
        live.input_log,
        live.t,
        noise_seed=8,
        mechanisms=[
            UsePlasticity.from_settings(learning.settings_log),
            SurpriseBirth.from_settings(birth.settings_log),
        ],
    )
    assert again.state_dict()["field"] == live.state_dict()["field"]
    assert again.mechanisms[1].state_dict() == birth.state_dict()


@pytest.mark.parametrize("wait", range(24, 30))  # around the birth, 26 ms after the input
def test_replay_switches_between_the_same_steps(wait: int) -> None:
    birth = SurpriseBirth(birth="surprise")
    live = LiveField(STILL, mechanisms=[birth])
    live.inject(pair(CUE, AFTER))
    _spikes(live, wait)
    birth.birth = "off"
    _spikes(live, 50)
    assert birth.born == (wait >= 26)
    mechs = [SurpriseBirth.from_settings(birth.settings_log)]
    again = replay(STILL, live.input_log, live.t, mechanisms=mechs)
    assert again.state_dict() == live.state_dict()


@pytest.mark.parametrize("birth", ["surprise", "off"])
@pytest.mark.parametrize("wait", [0, 10, 25, 333])  # also with a touch still on its way
def test_a_field_that_got_it_later_can_be_replayed(wait: int, birth: str) -> None:
    before = LiveField(noise_seed=8)
    _spikes(before, 120)
    before.inject(pair(CUE, AFTER))
    _spikes(before, wait)
    live = LiveField.from_state_dict(json.loads(json.dumps(before.state_dict())))
    late = SurpriseBirth(birth=birth)
    live.add_mechanism(late)
    live.inject(pair(CUE, AFTER))
    _spikes(live, 400)
    late.birth = "surprise"
    live.inject(pair((4, 5, 6), (12, 13, 14)))
    _spikes(live, 400)
    assert late.born or birth == "off"  # a place may fail to fire, so not always more
    mechs = [SurpriseBirth.from_settings(late.settings_log)]
    again = replay(live.physics, live.input_log, live.t, noise_seed=8, mechanisms=mechs)
    assert again.state_dict() == live.state_dict()


def test_command_line(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    first, second, log = (tmp_path / n for n in ("a.json", "b.json", "log.json"))
    inject = LiveLoop.inject

    def inject_and_wait(loop: LiveLoop, *args: object) -> None:
        """The loop takes an input at its next step. Lines typed with no gap can reach ``save``
        before that, and the saved field then lacks the input, so wait until it is in."""
        inject(loop, *args)
        until = time.monotonic() + 30.0
        while loop.status().inputs_waiting:
            assert time.monotonic() < until, "the loop never took the input"
            time.sleep(0.001)

    monkeypatch.setattr(LiveLoop, "inject", inject_and_wait)

    def run(typed: str, *args: str) -> str:
        monkeypatch.setattr(sys, "stdin", io.StringIO(typed + "\nq\n"))
        assert main(["--speed", "0", "--report-every", "0", *args]) == 0
        return capsys.readouterr().out

    def kept(path: Path) -> dict:
        return json.loads(path.read_text(encoding="utf-8"))["mechanisms"]

    typed = f"pair 1 2 3 - 9 10 11\npair 1 2 3\nbirth off\nbirth on\nlearn on\ns\nsave {first}"
    out = run(typed, "--birth", "surprise")
    assert "birth = off" in out and "? birth must be" in out and "? learn" in out
    assert "Sparks: " in out
    assert list(kept(first)) == ["surprise_birth"]
    run(f"pause\nsave {second}\nlog {log}", "--load", str(first))  # there without asking
    assert kept(second)["surprise_birth"]["birth"] == "off"
    rows = json.loads(Path(f"{log}.birth.json").read_text(encoding="utf-8"))
    assert [r["birth"] for r in rows] == ["surprise", "off"]
    inputs = [
        AppliedInput(r["t_ms"], Stimulus.of(r["schedule"], r["label"]))
        for r in json.loads(log.read_text(encoding="utf-8"))
    ]
    assert [len(i.stimulus.schedule) for i in inputs] == [6, 3]
    snap = json.loads(second.read_text(encoding="utf-8"))
    mechs = [SurpriseBirth.from_settings(rows)]
    again = replay(LiveField().physics, inputs, snap["t_ms"], mechanisms=mechs)
    assert json.loads(json.dumps(again.state_dict()["field"])) == snap["field"]
    run(f"save {second}", "--load", str(first), "--birth", "surprise")
    assert kept(second)["surprise_birth"]["birth"] == "surprise"

    run(f"save {first}")  # a snapshot from a run without it
    assert kept(first) == {}
    assert "? birth" in run("birth surprise", "--load", str(first))
    typed = f"pair 1 2 3 - 9 10 11\npause\nsave {second}\nlog {log}"
    run(typed, "--load", str(first), "--birth", "surprise")
    assert kept(second)["surprise_birth"]["birth"] == "surprise"
    mech = SurpriseBirth.from_settings(json.loads(Path(f"{log}.birth.json").read_text("utf-8")))
    inputs = [
        AppliedInput(r["t_ms"], Stimulus.of(r["schedule"], r["label"]))
        for r in json.loads(log.read_text(encoding="utf-8"))
    ]
    snap = json.loads(second.read_text(encoding="utf-8"))
    again = replay(LiveField().physics, inputs, snap["t_ms"], mechanisms=[mech])
    assert json.loads(json.dumps(again.state_dict())) == snap
