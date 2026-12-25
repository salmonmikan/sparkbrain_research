"""The use-dependent rule in the runtime: same as the experiment's, and a switch."""

from __future__ import annotations

import importlib.util
import io
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

np = pytest.importorskip("numpy")  # optional "learned" extra, not in .[dev]

from sparkbrain.runtime import LiveField, UsePlasticity, UseRule, poke, stroke  # noqa: E402
from sparkbrain.runtime.__main__ import main  # noqa: E402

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
