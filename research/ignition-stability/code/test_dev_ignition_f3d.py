from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import dev_ignition_f3d as f3d  # noqa: E402
import dev_sense_to_ignition_clock_probe as probe  # noqa: E402

from sparkbrain.engine import SparkBrain  # noqa: E402


def _stream(n: int = 14) -> list[dict]:
    # Six forward, a gap without evidence, then backward: exercises top change and re-ignition.
    rows = []
    for i in range(n):
        if i < 6:
            p, emitted = 0.95, True
        elif i < 8:
            p, emitted = None, False
        else:
            p, emitted = 0.05, True
        rows.append({"p_x": p, "emitted": emitted, "truth": "forward", "noise": False})
    return rows


@pytest.mark.parametrize("kind", ["pure1", "pure3", "reeval1", "reeval3"])
def test_f3f_ignores_evidence_free_reevaluation(kind: str) -> None:
    saved = probe.ProbeSparkBrain
    probe.ProbeSparkBrain = f3d._engine(f3d.F3fMixin, saved, "F3fProbeTest")
    try:
        base = probe.replay(_stream(), "evidence_competition", "base")
        probed = probe.replay(_stream(), "evidence_competition", kind)
    finally:
        probe.ProbeSparkBrain = saved
    assert [r["belief"] for r in probed] == [r["belief"] for r in base]
    assert [r["ignitions"] for r in probed] == [r["ignitions"] for r in base]
    assert any(r["belief"] == "backward" for r in base)


def test_candidates_default_to_the_evidence_clock_and_leave_sparkbrain_default() -> None:
    cls = f3d._engine(f3d.F3fMixin, SparkBrain, "F3fTest")
    assert cls().stability_clock == "evidence_competition"
    assert SparkBrain().stability_clock == "evaluation"


def _repeat_run(mixin: type | None) -> tuple[int, int]:
    saved = probe.ProbeSparkBrain
    probe.ProbeSparkBrain = f3d._engine(mixin, saved, "RepeatProbe")
    try:
        brain = probe.build_engine("evidence_competition")
    finally:
        probe.ProbeSparkBrain = saved
    for i in range(4):
        probe._evidence(brain, float(i), i, "motif_x", 0.55, f"obs:{i}:motif_x")
        brain.run()
    before = len(brain.ignitions)
    # Repeat an already-recorded evidence ID with zero strength after the cooldown.
    probe._evidence(brain, 4.0, 3, "motif_x", 0.0, "obs:3:motif_x")
    brain.run()
    return before, len(brain.ignitions) - before


def test_f3f_repeated_evidence_id_does_not_reignite() -> None:
    before, extra = _repeat_run(f3d.F3fMixin)
    assert before > 0
    assert extra == 0
