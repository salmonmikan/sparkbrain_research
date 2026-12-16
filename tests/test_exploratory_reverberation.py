from __future__ import annotations

import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")  # optional "learned" extra, not in .[dev]

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import exploratory_reverberation as er  # noqa: E402


def test_gain_scales_only_excitatory_edges() -> None:
    base = er.build_field(er.Physics(exc_gain=1.0))
    boosted = er.build_field(er.Physics(exc_gain=2.0))
    for key, edge in base.connections.items():
        other = boosted.connections[key].weight
        if edge.weight > 0:
            assert other == 2.0 * edge.weight
        else:
            assert other == edge.weight


def test_stroke_order_and_timing() -> None:
    fwd = er.stroke("forward")
    bwd = er.stroke("backward")
    assert [r for _, r, _ in fwd] == list(range(er.WIDTH))
    assert [r for _, r, _ in bwd] == list(range(er.WIDTH - 1, -1, -1))
    assert fwd[-1][0] + 6.0 == er.STROKE_MS


def test_noise_is_identical_between_stimulus_and_control() -> None:
    physics = er.Physics(exc_gain=1.0, noise_rate_hz=50.0, homeo_eta=0.0)
    a = er.Runner(physics, noise_seed=7)
    b = er.Runner(physics, noise_seed=7)
    a.run(50)
    b.run(50)
    assert a.spike_log == b.spike_log


def test_classify_outcomes() -> None:
    n = er.N_UNITS
    quiet = np.zeros((40, n))
    # died: nothing after the offset
    assert er.classify(quiet, quiet, 10)["outcome"] == "died"
    # reverberated for 10 steps then stopped
    stim = quiet.copy()
    stim[10:20, :10] = 1
    out = er.classify(stim, quiet, 10)
    assert out["outcome"] == "reverberated"
    assert out["lifetime_steps"] == 10
    # runaway: most units firing every step
    stim = quiet.copy()
    stim[10:, :] = 1
    out = er.classify(stim, quiet, 10)
    assert out["outcome"] == "runaway"
    assert out["lifetime_steps"] == 0
    # runaway then silence: lifetime still ends at the runaway onset
    stim = quiet.copy()
    stim[10:20, :] = 1
    out = er.classify(stim, quiet, 10)
    assert out["outcome"] == "runaway"
    assert out["lifetime_steps"] == 0
    assert out["died_at_step"] == 10
    # spontaneous runaway in the control wins over everything
    assert er.classify(stim, stim, 10)["outcome"] == "runaway_spontaneous"
    # kept going to the end without running away
    stim = quiet.copy()
    stim[10:, :10] = 1
    assert er.classify(stim, quiet, 10)["outcome"] == "kept_going"


def test_cross_seed_content_detects_separable_histories() -> None:
    rng = np.random.default_rng(0)
    rows = []
    for _ in range(4):
        fwd = np.r_[np.full(8, 5.0), np.zeros(8)] + rng.random(16)
        bwd = np.r_[np.zeros(8), np.full(8, 5.0)] + rng.random(16)
        rows.append({"probe_after_forward": fwd.tolist(), "probe_after_backward": bwd.tolist()})
    out = er.cross_seed_content(rows)
    assert out["pair_accuracy"] == 1.0
    assert out["margin"] > 0.5
    same = [
        {
            "probe_after_forward": r["probe_after_forward"],
            "probe_after_backward": r["probe_after_forward"],
        }
        for r in rows
    ]
    assert er.cross_seed_content(same)["margin"] == 0.0
