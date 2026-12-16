"""Opt-in Assembly revision: contradiction split and recency-weighted readout.

`IntegratedV05Brain` and `AssemblyPredictor` are unchanged. `RevisingV05Brain`
with a default `AssemblyRevisionConfig` behaves exactly like the base brain and
emits the same checkpoint payload. Enabling the flags adds two behaviours:

* contradiction split: when a mature Assembly's readout prediction is
  contradicted by the observed next event `split_after_misses` times in a row,
  the pattern that produced the latest contradicted prediction becomes a new
  Assembly. The new Assembly competes with the old one through the ordinary
  similarity match; its readout starts from the contradicting event.
* recency readout: before each new observation, the selected Assembly's
  readout table is multiplied by `readout_recency_decay` (< 1 weights recent
  outcomes more).
* `split_moves_contradictions`: on a split, the contradicting events of the
  streak are moved from the old Assembly's readout to the new one, so the old
  judgment is kept intact instead of absorbing the evidence against it.
* `cap_total_input_weight`: after each plasticity update, a unit whose total
  positive incoming weight exceeds its initial total is scaled back to that
  total. This stops continued potentiation from moving an already learned
  pathway (representation drift) while still allowing redistribution.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .assemblies import TemporalAssemblyMemory, pattern_similarity
from .brain import IntegratedV05Brain
from .contracts import ActivityPattern, AssemblyActivation
from .plasticity import V05PlasticityController
from .prediction import AssemblyPredictor


@dataclass(frozen=True, slots=True)
class AssemblyRevisionConfig:
    enable_contradiction_split: bool = False
    split_after_misses: int = 2
    readout_recency_decay: float = 1.0
    split_moves_contradictions: bool = False
    cap_total_input_weight: bool = False

    def __post_init__(self) -> None:
        if self.split_after_misses < 1:
            raise ValueError("split_after_misses must be at least 1")
        if not 0.0 < self.readout_recency_decay <= 1.0:
            raise ValueError("readout_recency_decay must be in (0, 1]")

    @property
    def active(self) -> bool:
        return (
            self.enable_contradiction_split
            or self.readout_recency_decay != 1.0
            or self.cap_total_input_weight
        )


@dataclass(slots=True)
class RecencyAssemblyPredictor(AssemblyPredictor):
    """Readout whose per-Assembly table decays before each new observation."""

    recency_decay: float = 1.0

    def observe(self, activation: AssemblyActivation | None, value: str | None) -> None:
        if activation is None or activation.suppressed or not activation.mature or value is None:
            return
        table = self.counts.setdefault(activation.assembly_id, {})
        if self.recency_decay != 1.0:
            for key in table:
                table[key] *= self.recency_decay
        table[value] = table.get(value, 0) + 1

    def state_dict(self) -> dict[str, Any]:
        row = AssemblyPredictor.state_dict(self)
        if self.recency_decay != 1.0:
            row["recency_decay"] = self.recency_decay
        return row

    @classmethod
    def from_state_dict(cls, value: dict[str, Any]) -> RecencyAssemblyPredictor:
        decay = float(value.get("recency_decay", 1.0))
        cast = float if decay != 1.0 else int
        row = cls(recency_decay=decay)
        row.counts = {
            str(assembly_id): {str(k): cast(v) for k, v in table.items()}
            for assembly_id, table in value["counts"].items()
        }
        return row


@dataclass(slots=True)
class ContradictionSplitter:
    config: AssemblyRevisionConfig = field(default_factory=AssemblyRevisionConfig)
    miss_streak: dict[str, int] = field(default_factory=dict)
    miss_events: dict[str, list[str]] = field(default_factory=dict)
    splits: list[dict[str, Any]] = field(default_factory=list)

    def after_outcome(
        self,
        memory: TemporalAssemblyMemory,
        predictor: AssemblyPredictor,
        activation: AssemblyActivation | None,
        pattern: ActivityPattern | None,
        next_event: str | None,
        episode_id: str,
    ) -> str | None:
        """Update the streak for the predicted Assembly; return a new Assembly ID on split.

        Call before the readout observes `next_event`, so the prediction checked
        is the one that was actually made.
        """
        if not self.config.enable_contradiction_split or next_event is None:
            return None
        if activation is None or activation.suppressed or not activation.mature:
            return None
        predicted = predictor.predict(activation).value
        if predicted is None:
            return None
        aid = activation.assembly_id
        if predicted == next_event:
            self.miss_streak.pop(aid, None)
            self.miss_events.pop(aid, None)
            return None
        self.miss_streak[aid] = self.miss_streak.get(aid, 0) + 1
        self.miss_events.setdefault(aid, []).append(next_event)
        if self.miss_streak[aid] < self.config.split_after_misses or pattern is None:
            return None
        # A child whose prototype is `pattern` wins best_match() only if it is strictly
        # more similar than every existing Assembly (ties go to the older ID). If some
        # Assembly already matches `pattern` as well, the child would be unreachable,
        # so do not split; the readout keeps learning on the existing Assembly.
        self_score = pattern_similarity(pattern, pattern)
        if any(
            pattern_similarity(c.prototype, pattern) >= self_score
            for c in memory.candidates.values()
        ):
            self.miss_streak.pop(aid, None)
            self.miss_events.pop(aid, None)
            return None
        if len(memory.candidates) >= memory.config.max_candidates:
            memory.prune(activation.time_ms)
        if len(memory.candidates) >= memory.config.max_candidates:
            return None
        child = memory._new_candidate(pattern, activation.time_ms, f"{episode_id}#split")
        events = self.miss_events.pop(aid, [next_event])
        if self.config.split_moves_contradictions:
            # Earlier misses were already observed by the parent; the current one
            # is withheld from the parent by the caller.
            parent = predictor.counts.setdefault(aid, {})
            for event in events[:-1]:
                parent[event] = max(0, parent.get(event, 0) - 1)
            table: dict[str, Any] = {}
            for event in events:
                table[event] = table.get(event, 0) + 1
            predictor.counts[child.assembly_id] = table
        else:
            predictor.counts[child.assembly_id] = {next_event: 1}
        self.miss_streak.pop(aid, None)
        self.splits.append(
            {
                "parent": aid,
                "child": child.assembly_id,
                "time_ms": activation.time_ms,
                "episode_id": episode_id,
                "pattern_id": pattern.pattern_id,
                "event": next_event,
            }
        )
        return child.assembly_id

    def state_dict(self) -> dict[str, Any]:
        return {
            "config": asdict(self.config),
            "miss_streak": dict(sorted(self.miss_streak.items())),
            "miss_events": {k: list(v) for k, v in sorted(self.miss_events.items())},
            "splits": list(self.splits),
        }

    @classmethod
    def from_state_dict(cls, value: dict[str, Any]) -> ContradictionSplitter:
        row = cls(AssemblyRevisionConfig(**value["config"]))
        row.miss_streak = {str(k): int(v) for k, v in value["miss_streak"].items()}
        row.miss_events = {
            str(k): [str(e) for e in v] for k, v in value.get("miss_events", {}).items()
        }
        row.splits = [dict(item) for item in value["splits"]]
        return row


class InputCapPlasticityController(V05PlasticityController):
    """Plasticity whose per-unit total positive input weight never exceeds its initial value."""

    __slots__ = ("initial_input", "scaled_targets")

    def bind(self, field_state: Any) -> None:
        self.initial_input = {
            unit: sum(edge.weight for edge in field_state.incoming[unit] if edge.weight > 0)
            for unit in field_state.units
            if any(edge.weight > 0 for edge in field_state.incoming[unit])
        }
        self.scaled_targets = 0

    def apply(self, field: Any, spikes: Any) -> int:
        count = V05PlasticityController.apply(self, field, spikes)
        for target, budget in self.initial_input.items():
            positive = [edge for edge in field.incoming[target] if edge.weight > 0]
            total = sum(edge.weight for edge in positive)
            if total > budget + 1e-12:
                factor = budget / total
                for edge in positive:
                    edge.weight *= factor
                self.scaled_targets += 1
        return count

    def cap_state(self) -> dict[str, Any]:
        return {
            "initial_input": {str(k): v for k, v in sorted(self.initial_input.items())},
            "scaled_targets": self.scaled_targets,
        }


class RevisingV05Brain(IntegratedV05Brain):
    """`IntegratedV05Brain` with opt-in contradiction split and recency readout."""

    def __init__(
        self,
        *args: Any,
        revision_config: AssemblyRevisionConfig | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        self.revision_config = revision_config or AssemblyRevisionConfig()
        if self.revision_config.readout_recency_decay != 1.0:
            self.predictor = RecencyAssemblyPredictor(
                recency_decay=self.revision_config.readout_recency_decay
            )
        if self.revision_config.cap_total_input_weight:
            controller = InputCapPlasticityController(self.plasticity.config)
            controller.bind(self.base.field)
            self.plasticity = controller
        self.splitter = ContradictionSplitter(self.revision_config)
        self._pending_pattern: ActivityPattern | None = None
        self._pending_episode_id: str | None = None

    def process_episode(self, *args: Any, **kwargs: Any):
        result = super().process_episode(*args, **kwargs)
        activation = self.pending_activation
        self._pending_pattern = (
            next((p for p in result.patterns if p.pattern_id == activation.pattern_id), None)
            if activation is not None
            else None
        )
        self._pending_episode_id = str(result.metadata.get("episode_id", ""))
        return result

    def learn_outcome(self, *, next_event: str | None, reward: float | None) -> None:
        child = None
        if self.config.enable_prediction:
            child = self.splitter.after_outcome(
                self.assemblies,
                self.predictor,
                self.pending_activation,
                self._pending_pattern,
                next_event,
                self._pending_episode_id or "",
            )
        if child is not None and self.revision_config.split_moves_contradictions:
            next_event = None  # the contradicting event belongs to the new Assembly
        super().learn_outcome(next_event=next_event, reward=reward)

    def state_dict(self) -> dict[str, Any]:
        payload = super().state_dict()
        if self.revision_config.active:
            payload["revision"] = {
                "splitter": self.splitter.state_dict(),
                "pending_pattern": (
                    self._pending_pattern.as_dict() if self._pending_pattern else None
                ),
                "pending_episode_id": self._pending_episode_id,
            }
            if isinstance(self.plasticity, InputCapPlasticityController):
                payload["revision"]["input_cap"] = self.plasticity.cap_state()
        return payload

    @classmethod
    def load_checkpoint(cls, path: str | Path) -> RevisingV05Brain:
        brain = super().load_checkpoint(path)
        payload = json.loads(Path(path).read_text(encoding="utf-8"))["payload"]
        revision = payload.get("revision")
        brain.revision_config = AssemblyRevisionConfig()
        brain.splitter = ContradictionSplitter(brain.revision_config)
        brain._pending_pattern = None
        brain._pending_episode_id = None
        if revision is not None:
            brain.splitter = ContradictionSplitter.from_state_dict(revision["splitter"])
            brain.revision_config = brain.splitter.config
            brain.predictor = RecencyAssemblyPredictor.from_state_dict(payload["predictor"])
            row = revision["pending_pattern"]
            if row is not None:
                row = dict(row)
                for key in ("ordered_units", "relative_bins", "unit_ids"):
                    row[key] = tuple(row[key])
                brain._pending_pattern = ActivityPattern(**row)
            brain._pending_episode_id = revision["pending_episode_id"]
            cap = revision.get("input_cap")
            if cap is not None:
                controller = InputCapPlasticityController.from_state_dict(payload["plasticity"])
                controller.initial_input = {
                    int(k): float(v) for k, v in cap["initial_input"].items()
                }
                controller.scaled_targets = int(cap["scaled_targets"])
                brain.plasticity = controller
        return brain
