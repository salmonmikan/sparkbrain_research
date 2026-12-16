"""Checks the result record and the learning rule without rerunning the full experiment.

Not under ``tests/``, so CI does not collect it. Run by hand:
``python -m pytest research/firing-and-wiring/code/test_run.py``
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))

import run  # noqa: E402
from claims import result_problems  # noqa: E402

MAIN = ROOT / "research/firing-and-wiring/results/main"


def test_metrics_match_summary() -> None:
    cells = json.loads((MAIN / "summary.json").read_text(encoding="utf-8"))
    recorded = json.loads((MAIN / "result.json").read_text(encoding="utf-8"))
    assert run.metrics_from_summary(cells) == recorded["metrics"]
    assert result_problems(recorded) == []


def test_off_changes_no_weight() -> None:
    warm = run.er.Runner(run.PHYSICS[run.MAIN_PHYS], noise_seed=1)
    warm.run(200.0)
    row = run.history_run(warm, "forward", "off", run.Plasticity())
    assert row["delta_w_abs"] == 0.0


def test_scaled_keeps_incoming_total() -> None:
    warm = run.er.Runner(run.PHYSICS[run.MAIN_PHYS], noise_seed=1)
    warm.run(200.0)
    learner = run.Learner(warm, run.Plasticity(eta=0.3, scaled=True))
    warm.stimulate(run.er.stroke("forward"))
    learner.run(run.er.STROKE_MS, learn=True)
    assert learner.abs_change() > 0
    for unit, edges in learner.incoming_exc.items():
        total = sum(e.weight for e in edges)
        assert abs(total - learner.incoming_total0[unit]) < 1e-9


def test_later_source_spike_in_same_ms_does_not_hide_earlier_one() -> None:
    """#227 review: source at 90 and 100.8 ms, target at 100.2 ms -> the 90 ms spike counts."""
    runner = run.er.Runner(run.PHYSICS[run.MAIN_PHYS], noise_seed=1)
    learner = run.Learner(runner, run.Plasticity(eta=0.1))
    s, t = sorted(learner.exc)[0]
    learner.last[s] = 90.0

    def fake_run(_ms: float) -> None:
        runner.spike_log.extend([(100.8, s), (100.2, t)])  # out of order on purpose

    runner.run = fake_run  # type: ignore[method-assign]
    learner.step(learn=True)
    edge = runner.field.connections[(s, t)]
    assert edge.weight > learner.w0[(s, t)]
    assert learner.last[s] == 100.8
