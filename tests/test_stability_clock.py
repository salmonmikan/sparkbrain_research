from __future__ import annotations

import gzip
import json
from pathlib import Path

import pytest

from sparkbrain.engine import SparkBrain
from sparkbrain.model import BrainConfig, EventKind, Spark, SparkKind
from sparkbrain.worlds import SwitchWorld, run_scenario

ROOT = Path(__file__).resolve().parents[1]
RETAINED_166 = ROOT / "artifacts/exploratory/event_clock/raw_episodes.jsonl.gz"


def _brain(clock: str | None, *, stability: int = 4, bonus: float = 0.0) -> SparkBrain:
    config = BrainConfig(random_seed=7, stability_evaluations=stability,
                         temporal_coherence_bonus=bonus)
    brain = SparkBrain(config) if clock is None else SparkBrain(config, stability_clock=clock)
    for spark_id in ("target", "padding"):
        brain.add_spark(Spark(id=spark_id, label=spark_id, kind=SparkKind.HYPOTHESIS,
                              organ=f"organ:{spark_id}", competition_group=f"g:{spark_id}",
                              threshold=100.0, base_threshold=100.0, decay_tau=2.5))
    return brain


def _run_primary(brain: SparkBrain, padding: int, kind: EventKind) -> SparkBrain:
    for index, time in enumerate((0.0, 0.01)):
        brain.schedule(time=time, kind=EventKind.STIMULUS, source="external", target="target",
                       strength=0.6, priority=0, evidence_id=f"genuine:{index}",
                       evidence_label=f"observation:{index}",
                       metadata={"origin_kind": "external", "sensor": f"sensor:{index}"})
        brain.run()
    for _ in range(padding):
        brain.schedule(time=0.01, kind=kind, source="padding", target="padding", strength=0.0,
                       priority=10, metadata={"origin_kind": "internal"})
        brain.run()
    return brain


def test_default_clock_reproduces_retained_166_primary_contrast() -> None:
    retained = {}
    with gzip.open(RETAINED_166, "rt", encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            cell = row["cell"]
            if (cell["strength"], cell["sources"], cell["stability"], cell["bonus"],
                    cell["gap"], cell["padding_kind"]) == (0.6, 2, 4, 0.0, 0.0, "hypothesis"):
                retained[cell["padding_count"]] = row["metrics"]["target_stability_at_end"]
    for count, expected in retained.items():
        brain = _run_primary(_brain(None), count, EventKind.PROPAGATION)
        assert brain._stability["target"] == expected
        assert bool(brain.ignitions) is (count >= 2)


@pytest.mark.parametrize("kind", [EventKind.PROPAGATION, EventKind.INHIBITION])
def test_evidence_competition_ignores_unrelated_zero_strength_events(kind: EventKind) -> None:
    brain = _run_primary(_brain("evidence_competition"), 4, kind)
    assert brain._stability["target"] == 2
    assert brain.ignitions == []


def test_default_checkpoint_has_no_new_fields_and_switchworld_is_unchanged() -> None:
    events = SwitchWorld.random_episode(seed=100, steps=12)
    default_brain, default_frames = run_scenario(events)
    explicit_brain, explicit_frames = run_scenario(
        events, brain=_switch_brain("evaluation")
    )
    state = default_brain.state_dict()
    assert "stability_clock" not in state and "stability_credited" not in state
    assert state == explicit_brain.state_dict()
    assert [f.prediction for f in default_frames] == [f.prediction for f in explicit_frames]


def _switch_brain(clock: str) -> SparkBrain:
    from sparkbrain import worlds

    original = worlds.SparkBrain
    worlds.SparkBrain = lambda config=None: original(  # type: ignore[assignment]
        config, stability_clock=clock
    )
    try:
        return worlds.build_reference_brain()
    finally:
        worlds.SparkBrain = original


def test_evidence_competition_checkpoint_round_trip_continues_identically() -> None:
    events = SwitchWorld.random_episode(seed=101, steps=10)
    brain, _ = run_scenario(events[:5], brain=_switch_brain("evidence_competition"))
    state = brain.state_dict()
    assert state["stability_clock"] == "evidence_competition"
    normalized = json.loads(json.dumps(state))
    restored = SparkBrain.from_state_dict(normalized)
    assert restored.stability_clock == "evidence_competition"
    assert json.loads(json.dumps(restored.state_dict())) == normalized
    _, continued = run_scenario(events[5:], brain=brain)
    _, resumed = run_scenario(events[5:], brain=restored)
    assert [f.prediction for f in continued] == [f.prediction for f in resumed]
    assert brain._stability == restored._stability


def test_unknown_stability_clock_is_rejected() -> None:
    with pytest.raises(ValueError, match="stability_clock"):
        SparkBrain(BrainConfig(), stability_clock="wall_time")
