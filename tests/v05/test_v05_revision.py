from __future__ import annotations

import pytest

from sparkbrain.v04.contracts import SignalPulse
from sparkbrain.v05.assemblies import AssemblyConfig, TemporalAssemblyMemory
from sparkbrain.v05.brain import IntegratedV05Brain, V05BrainConfig
from sparkbrain.v05.contracts import ActivityPattern, AssemblyActivation
from sparkbrain.v05.prediction import AssemblyPredictor
from sparkbrain.v05.revision import (
    AssemblyRevisionConfig,
    ContradictionSplitter,
    RecencyAssemblyPredictor,
    RevisingV05Brain,
)


def _pattern(pattern_id: str, units: tuple[int, ...]) -> ActivityPattern:
    return ActivityPattern(
        pattern_id=pattern_id,
        start_ms=10.0,
        end_ms=12.0,
        ordered_units=units,
        relative_bins=tuple(range(len(units))),
        unit_ids=tuple(sorted(units)),
        spike_count=len(units),
    )


def _activation(aid: str, pattern_id: str = "p") -> AssemblyActivation:
    return AssemblyActivation(
        assembly_id=aid,
        pattern_id=pattern_id,
        time_ms=12.0,
        similarity=0.9,
        occurrences=5,
        episode_count=5,
        mature=True,
        unit_ids=(1, 2, 3),
    )


def _episodes(n: int) -> list[list[SignalPulse]]:
    rows = []
    for index in range(n):
        start = index * 200.0
        order = "AFC" if index % 3 else "CFA"
        rows.append(
            [
                SignalPulse(start + offset, channel, 1.18)
                for channel, offset in zip(order, (8, 13, 15), strict=True)
            ]
            + [SignalPulse(start + 40, "Q", 1.18)]
        )
    return rows


def _drive(brain: IntegratedV05Brain, n: int) -> list[object]:
    out = []
    for index, pulses in enumerate(_episodes(n)):
        result = brain.process_episode(pulses, episode_id=f"e{index}", explore_action=False)
        out.append((result.prediction.as_dict(), result.state_hash))
        brain.learn_outcome(next_event=str(index % 3 == 0), reward=None)
    return out


def test_default_revision_brain_is_identical_to_base_brain() -> None:
    config = V05BrainConfig(topology_seed=41, enable_action=False)
    base = IntegratedV05Brain(config, assembly_config=AssemblyConfig(max_candidates=32))
    revising = RevisingV05Brain(config, assembly_config=AssemblyConfig(max_candidates=32))
    assert type(revising.predictor) is AssemblyPredictor
    assert _drive(base, 8) == _drive(revising, 8)
    assert base.state_dict() == revising.state_dict()
    assert "revision" not in revising.state_dict()


def test_recency_readout_prefers_recent_outcomes() -> None:
    activation = _activation("assembly-0001")
    plain, recent = AssemblyPredictor(), RecencyAssemblyPredictor(recency_decay=0.5)
    for value in ("1", "1", "1", "0", "0"):
        plain.observe(activation, value)
        recent.observe(activation, value)
    assert plain.predict(activation).value == "1"
    assert recent.predict(activation).value == "0"
    restored = RecencyAssemblyPredictor.from_state_dict(recent.state_dict())
    assert restored.counts == recent.counts and restored.recency_decay == 0.5
    assert "recency_decay" not in RecencyAssemblyPredictor().state_dict()


def test_contradiction_split_creates_competing_assembly() -> None:
    memory = TemporalAssemblyMemory(AssemblyConfig(max_candidates=8))
    old = _pattern("old", (1, 2, 3))
    new = _pattern("new", (3, 2, 1))
    for episode in ("a", "b", "c"):
        memory.observe(old, time_ms=1.0, episode_id=episode)
    predictor = AssemblyPredictor(counts={"assembly-0001": {"1": 5}})
    activation = _activation("assembly-0001", "new")
    splitter = ContradictionSplitter(AssemblyRevisionConfig(enable_contradiction_split=True))

    assert splitter.after_outcome(memory, predictor, activation, new, "0", "e1") is None
    assert splitter.miss_streak == {"assembly-0001": 1}
    child = splitter.after_outcome(memory, predictor, activation, new, "0", "e2")
    assert child == "assembly-0002"
    assert memory.candidates[child].prototype == new
    assert predictor.counts[child] == {"0": 1}
    assert splitter.miss_streak == {}
    assert memory.best_match(new)[0].assembly_id == child
    assert memory.best_match(old)[0].assembly_id == "assembly-0001"
    restored = ContradictionSplitter.from_state_dict(splitter.state_dict())
    assert restored.state_dict() == splitter.state_dict()


def test_no_split_when_child_would_tie_with_an_existing_assembly() -> None:
    memory = TemporalAssemblyMemory(AssemblyConfig(max_candidates=4))
    pattern = _pattern("p", (1, 2, 3))
    for episode in ("a", "b", "c"):
        memory.observe(pattern, time_ms=1.0, episode_id=episode)
    predictor = AssemblyPredictor(counts={"assembly-0001": {"old": 100}})
    activation = _activation("assembly-0001")
    for move in (False, True):
        splitter = ContradictionSplitter(
            AssemblyRevisionConfig(
                enable_contradiction_split=True,
                split_after_misses=1,
                split_moves_contradictions=move,
            )
        )
        for index in range(6):
            assert splitter.after_outcome(
                memory, predictor, activation, pattern, "new", f"e{index}"
            ) is None
        assert splitter.miss_streak == {} and splitter.splits == []
    assert list(memory.candidates) == ["assembly-0001"]
    assert predictor.counts == {"assembly-0001": {"old": 100}}


def test_correct_prediction_resets_streak_and_disabled_split_is_inert() -> None:
    memory = TemporalAssemblyMemory()
    pattern = _pattern("p", (1, 2))
    for episode in ("a", "b", "c"):
        memory.observe(pattern, time_ms=1.0, episode_id=episode)
    predictor = AssemblyPredictor(counts={"assembly-0001": {"1": 2}})
    activation = _activation("assembly-0001")
    on = ContradictionSplitter(AssemblyRevisionConfig(enable_contradiction_split=True))
    on.after_outcome(memory, predictor, activation, pattern, "0", "e1")
    on.after_outcome(memory, predictor, activation, pattern, "1", "e2")
    assert on.miss_streak == {}
    off = ContradictionSplitter()
    for episode in ("e3", "e4", "e5"):
        assert off.after_outcome(memory, predictor, activation, pattern, "0", episode) is None
    assert len(memory.candidates) == 1


def test_revision_config_validation() -> None:
    with pytest.raises(ValueError):
        AssemblyRevisionConfig(split_after_misses=0)
    with pytest.raises(ValueError):
        AssemblyRevisionConfig(readout_recency_decay=0.0)
    assert not AssemblyRevisionConfig().active


def test_active_revision_checkpoint_round_trip(tmp_path) -> None:
    config = V05BrainConfig(topology_seed=41, enable_action=False)
    brain = RevisingV05Brain(
        config,
        assembly_config=AssemblyConfig(max_candidates=32),
        revision_config=AssemblyRevisionConfig(
            enable_contradiction_split=True, split_after_misses=1, readout_recency_decay=0.8
        ),
    )
    _drive(brain, 6)
    path = tmp_path / "brain.json"
    brain.save_checkpoint(path)
    restored = RevisingV05Brain.load_checkpoint(path)
    assert restored.state_dict() == brain.state_dict()
    assert restored.revision_config == brain.revision_config
    assert isinstance(restored.predictor, RecencyAssemblyPredictor)


def test_split_can_move_contradicting_events_to_the_new_assembly() -> None:
    memory = TemporalAssemblyMemory(AssemblyConfig(max_candidates=8))
    old, new = _pattern("old", (1, 2, 3)), _pattern("new", (3, 2, 1))
    for episode in ("a", "b", "c"):
        memory.observe(old, time_ms=1.0, episode_id=episode)
    predictor = AssemblyPredictor(counts={"assembly-0001": {"0": 5}})
    activation = _activation("assembly-0001", "new")
    splitter = ContradictionSplitter(
        AssemblyRevisionConfig(enable_contradiction_split=True, split_moves_contradictions=True)
    )
    assert splitter.after_outcome(memory, predictor, activation, new, "1", "e1") is None
    predictor.observe(activation, "1")  # the brain lets the parent see the first miss
    child = splitter.after_outcome(memory, predictor, activation, new, "1", "e2")
    assert predictor.counts["assembly-0001"] == {"0": 5, "1": 0}
    assert predictor.counts[child] == {"1": 2}


def test_input_cap_keeps_total_positive_input_at_or_below_initial(tmp_path) -> None:
    config = V05BrainConfig(topology_seed=41, enable_action=False)
    brain = RevisingV05Brain(
        config,
        assembly_config=AssemblyConfig(max_candidates=32),
        revision_config=AssemblyRevisionConfig(cap_total_input_weight=True),
    )
    budgets = dict(brain.plasticity.initial_input)
    _drive(brain, 12)
    field = brain.base.field
    for unit, budget in budgets.items():
        total = sum(e.weight for e in field.incoming[unit] if e.weight > 0)
        assert total <= budget + 1e-9
    assert brain.plasticity.scaled_targets > 0
    path = tmp_path / "brain.json"
    brain.save_checkpoint(path)
    restored = RevisingV05Brain.load_checkpoint(path)
    assert restored.state_dict() == brain.state_dict()
    assert restored.plasticity.initial_input == brain.plasticity.initial_input
