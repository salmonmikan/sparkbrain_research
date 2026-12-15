from __future__ import annotations

import importlib.util
from pathlib import Path

from sparkbrain.v04.contracts import SignalPulse
from sparkbrain.v05.worlds import MOTIF_X, MotifEpisode, make_episode

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "assembly_decision", ROOT / "scripts/exploratory_assembly_decision.py"
)
assert SPEC and SPEC.loader
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def _episode(pulses: list[SignalPulse]) -> MotifEpisode:
    return MotifEpisode("e", "motif", "motif_x", tuple(pulses), "outcome-0", "action-0")


def _pulse(time_ms: float, channel: str, magnitude: float = 1.0, polarity: int = 1) -> SignalPulse:
    return SignalPulse(time_ms=time_ms, channel=channel, magnitude=magnitude, polarity=polarity)


def test_strong_order_domain():
    assert runner.strong_order(_episode([_pulse(8.0, "A"), _pulse(15.0, "C")])) == [1.0, 0.0]
    assert runner.strong_order(_episode([_pulse(15.0, "A"), _pulse(8.0, "C")])) == [0.0, 1.0]
    assert runner.strong_order(_episode([_pulse(8.0, "A"), _pulse(8.0, "C")])) == [0.0, 0.0]
    assert runner.strong_order(_episode([_pulse(8.0, "A")])) == [0.0, 0.0]
    assert runner.strong_order(
        _episode([_pulse(8.0, "A"), _pulse(9.0, "A"), _pulse(15.0, "C")])
    ) == [0.0, 0.0]
    assert runner.strong_order(
        _episode([_pulse(8.0, "A", polarity=-1), _pulse(15.0, "C")])
    ) == [0.0, 0.0]


def test_raster_preserves_mass_and_time_bins():
    episode = make_episode(seed=1, index=0, motif=MOTIF_X, start_ms=1000.0)
    vector = runner.raster(episode, 1000.0)
    assert len(vector) == 12 * 41
    assert abs(sum(vector) - sum(p.magnitude for p in episode.pulses)) < 1e-9
    bins = 41
    a_bin = next(i for i, v in enumerate(vector[:bins]) if v > 0.5)
    c_bin = next(i for i, v in enumerate(vector[2 * bins : 3 * bins]) if v > 0.5)
    assert a_bin == 8 and c_bin == 15


def test_readout_is_calibrated_and_separates_toy_data():
    rows = [[1.0, 0.0]] * 8 + [[0.0, 1.0]] * 8
    labels = [1] * 8 + [0] * 8
    model = runner.fit_logistic(rows, labels)
    assert abs(model["teaching_confidence"] - 0.8) < 1e-6
    assert runner.predict(model, [1.0, 0.0]) > 0.85
    assert runner.predict(model, [0.0, 1.0]) < 0.15
    swapped = runner.fit_logistic(rows, [1 - y for y in labels])
    assert runner.predict(swapped, [1.0, 0.0]) < 0.15


def test_evidence_events_withhold_below_tau_and_are_antisymmetric():
    assert runner.evidence_events(0.55) is None
    events = dict(runner.evidence_events(0.9))
    assert events["motif_x"] > 0 and abs(events["motif_x"] + events["motif_y"]) < 1e-12
    assert abs(events["motif_x"] - 0.6 * 0.8) < 1e-9


def test_engine_needs_agreeing_observations_before_ignition():
    plan = [{"regime": "motif_x", "motif": "motif_x", "noise": False}] * 4
    model = runner.fit_logistic([[1.0], [0.0]] * 4, [1, 0] * 4)
    rows = runner.run_engine([[1.0]] * 4, model, plan, [False] * 4)
    assert rows[0]["decision"] == "withheld"
    assert rows[-1]["decision"] == "correct"
    assert any(r["ignitions"] for r in rows)
    none_rows = runner.run_engine([None] * 4, None, plan, [False] * 4)
    assert all(r["decision"] == "withheld" and not r["emitted"] for r in none_rows)


def test_dropped_streams_reuse_source_pulses():
    for name, source in (("dropout50", "jitter_switch"), ("noise_dropped", "noise_interleaved")):
        a = runner.make_stream(name, seed=5501, start_ms=0.0)
        b = runner.make_stream(source, seed=5501, start_ms=0.0)
        assert [e.pulses for e, _s, _p in a] == [e.pulses for e, _s, _p in b]
        assert any(spec["drop"] for _e, _s, spec in a)
        assert not any(spec["drop"] for _e, _s, spec in b)


def test_stream_plans_have_expected_shapes():
    for name in runner.PROTOCOL["streams"]:
        plan = runner.stream_plan(name, 6)
        assert len(plan) in {12, 24}
        assert all(spec["regime"] in {"motif_x", "motif_y"} for spec in plan)
    noise = runner.stream_plan("noise_interleaved", 6)
    assert sum(spec["noise"] for spec in noise) == 6


def test_correction_latency_uses_real_switches_only():
    def row(truth, belief):
        return {"truth": truth, "belief": belief}

    rows = [row("x", None), row("x", None), row("x", "x")]
    rows += [row("y", "x"), row("y", "y"), row("y", "y")]
    assert runner.switch_boundaries(rows) == [3]
    assert runner.correction_latencies(rows, 6) == [1]
    assert runner.initial_latency(rows, 6) == 2
    constant = [row("x", None)] * 4 + [row("x", "x")] * 2
    assert runner.correction_latencies(constant, 6) == []
    assert runner.initial_latency(constant, 6) == 4
    never = [row("x", None)] * 3 + [row("y", "x")] * 3
    assert runner.correction_latencies(never, 6) == [6]
