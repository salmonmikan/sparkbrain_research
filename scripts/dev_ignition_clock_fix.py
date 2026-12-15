"""Development-only comparison of stability-clock fixes for the legacy engine (#166 follow-up).

NON_EVIDENTIARY. The runtime in ``src/`` is not modified: the candidate fixes are subclasses
that differ from ``SparkBrain`` only in when the Coalition stability counter may advance.

- ``evaluation`` (current): every Coalition evaluation with an unchanged top adds one.
- ``evidence`` (F1): only evaluations triggered by an event that recorded external evidence add one.
- ``time`` (F2): at most one addition per distinct evaluation timestamp.

Top changes, scoring and the ignition decision still run on every evaluation.
Pre-registration: docs/research/ignition_event_clock_fix_dev_20261215.md
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from collections import Counter
from pathlib import Path
from statistics import mean
from typing import Any

from sparkbrain import benchmark as legacy_benchmark
from sparkbrain import worlds as legacy_worlds
from sparkbrain.engine import SparkBrain
from sparkbrain.model import Coalition
from sparkbrain.worlds import SwitchWorld

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import exploratory_event_clock as event_clock  # noqa: E402

CLOCKS = ("evaluation", "evidence", "time")
PROTOCOL_PATH = "configs/experiments/exploratory/event_clock/protocol.json"


class ClockedSparkBrain(SparkBrain):
    """SparkBrain whose stability counter advances on a selectable clock."""

    stability_clock = "evaluation"

    def _process_event(self, event):  # type: ignore[no-untyped-def]
        self._clock_evidence_recorded = False
        super()._process_event(event)

    def _record_evidence(self, spark, event):  # type: ignore[no-untyped-def]
        if event.evidence_id and event.metadata.get("origin_kind") == "external":
            self._clock_evidence_recorded = True
        super()._record_evidence(spark, event)

    def _may_advance(self, now: float) -> bool:
        if self.stability_clock == "evaluation":
            return True
        if self.stability_clock == "evidence":
            return bool(getattr(self, "_clock_evidence_recorded", False))
        if self.stability_clock == "time":
            last = getattr(self, "_clock_last_advance_time", -math.inf)
            return now > last
        raise ValueError(f"unknown stability clock: {self.stability_clock}")

    def _evaluate_coalitions(self, now: float) -> None:
        # Copy of SparkBrain._evaluate_coalitions; only the same-top increment is gated.
        coalitions: list[Coalition] = []
        expired: list[str] = []
        for spark_id in sorted(self._active_hypotheses):
            spark = self.sparks[spark_id]
            self._touch(spark, now)
            if abs(spark.activation) < self.config.active_epsilon and not spark.supports:
                expired.append(spark_id)
                continue
            positive_records = self._live_records(spark.supports.values(), now)
            negative_records = self._live_records(spark.contradictions.values(), now)
            source_names = {record.source for record, _ in positive_records}
            evidence_strength = sum(
                max(0.0, record.strength) * recency for record, recency in positive_records
            )
            contradiction = sum(
                abs(record.strength) * recency for record, recency in negative_records
            )
            base_score = (
                max(0.0, spark.activation)
                + 0.08 * evidence_strength
                + self.config.diversity_bonus * max(0, len(source_names) - 1)
                - self.config.contradiction_penalty * contradiction
            )
            coalitions.append(
                Coalition(
                    id=f"coalition:{spark.id}",
                    hypothesis_id=spark.id,
                    label=spark.label,
                    members=tuple(sorted({record.label for record, _ in positive_records})),
                    score=base_score,
                    activation=spark.activation,
                    evidence_strength=evidence_strength,
                    diversity=len(source_names),
                    stability=0,
                    contradiction=contradiction,
                )
            )
        for spark_id in expired:
            self._active_hypotheses.discard(spark_id)
        if not coalitions:
            self.last_coalitions = []
            return

        coalitions.sort(key=lambda coalition: coalition.score, reverse=True)
        top_id = coalitions[0].hypothesis_id
        if top_id == self._last_top_hypothesis:
            if self._may_advance(now):
                self._stability[top_id] += 1
                self._clock_last_advance_time = now
        else:
            for hypothesis_id in list(self._stability):
                self._stability[hypothesis_id] = max(0, self._stability[hypothesis_id] - 1)
            self._stability[top_id] = 1
            self._last_top_hypothesis = top_id
            self._clock_last_advance_time = now

        enriched = [
            Coalition(
                id=c.id,
                hypothesis_id=c.hypothesis_id,
                label=c.label,
                members=c.members,
                score=c.score
                + self.config.temporal_coherence_bonus
                * min(self._stability[c.hypothesis_id], 4),
                activation=c.activation,
                evidence_strength=c.evidence_strength,
                diversity=c.diversity,
                stability=self._stability[c.hypothesis_id],
                contradiction=c.contradiction,
            )
            for c in coalitions
        ]
        enriched.sort(key=lambda coalition: coalition.score, reverse=True)
        self.last_coalitions = enriched
        self._maybe_ignite(now, enriched)


def clocked(clock: str) -> type[ClockedSparkBrain]:
    if clock not in CLOCKS:
        raise ValueError(clock)
    return type(f"ClockedSparkBrain_{clock}", (ClockedSparkBrain,), {"stability_clock": clock})


class _patched_brain_class:
    """Swap the SparkBrain class used by the existing builders (development only)."""

    def __init__(self, cls: type[SparkBrain]) -> None:
        self.cls = cls

    def __enter__(self) -> None:
        self.saved = (event_clock.SparkBrain, legacy_worlds.SparkBrain)
        event_clock.SparkBrain = self.cls
        legacy_worlds.SparkBrain = self.cls

    def __exit__(self, *exc: object) -> None:
        event_clock.SparkBrain, legacy_worlds.SparkBrain = self.saved


def load_frozen_protocol() -> dict[str, Any]:
    raw = subprocess.check_output(["git", "show", f"HEAD:{PROTOCOL_PATH}"], cwd=ROOT)
    if event_clock.sha256(raw) != event_clock.PROTOCOL_SHA256:
        raise ValueError("frozen #166 protocol bytes differ")
    return json.loads(raw)


def defect_grid(clock: str, protocol: dict[str, Any]) -> list[dict[str, Any]]:
    with _patched_brain_class(clocked(clock)):
        return [event_clock.run_episode(cell, protocol) for cell in event_clock.cells(protocol)]


def _base_key(cell: dict[str, Any]) -> tuple[Any, ...]:
    return tuple(cell[name] for name in ("strength", "sources", "stability", "bonus", "gap"))


def defect_metrics(rows: list[dict[str, Any]], reference: list[dict[str, Any]]) -> dict[str, Any]:
    p1 = sum(bool(row["metrics"]["post_padding_first_ignition"]) for row in rows)
    first = {
        (_base_key(r["cell"]), r["cell"]["padding_kind"], r["cell"]["padding_count"]):
        r["metrics"]["first_ignition_time"]
        for r in rows
    }
    p2 = 0
    pairs = 0
    for (base, kind, count), onset in first.items():
        if kind != "hypothesis":
            continue
        for control in ("sensory", "reward"):
            pairs += 1
            p2 += onset != first[(base, control, count)]
    ref_none = {
        _base_key(r["cell"]): r["metrics"]["first_ignition_time"]
        for r in reference
        if r["cell"]["padding_count"] == 0
    }
    none_rows = [r for r in rows if r["cell"]["padding_count"] == 0]
    p3 = sum(
        r["metrics"]["first_ignition_time"] == ref_none[_base_key(r["cell"])] for r in none_rows
    )
    padded_first = Counter(
        (r["cell"]["gap"], r["cell"]["bonus"], r["cell"]["stability"])
        for r in rows
        if r["metrics"]["post_padding_first_ignition"]
    )
    return {
        "P1_padding_induced_first_ignitions": p1,
        "P2_onset_differences": p2,
        "P2_pairs": pairs,
        "P3_no_padding_onset_unchanged": p3,
        "P3_cells": len(none_rows),
        "padding_first_by_gap_bonus_stability": {
            f"gap={g},bonus={b},stab={s}": n for (g, b, s), n in sorted(padded_first.items())
        },
    }


SWITCH_METRICS = (
    "accuracy_all_steps",
    "accuracy_when_decided",
    "coverage",
    "mean_switch_latency",
    "recovery_rate",
    "unresolved_switches",
    "revision_recall",
    "false_ignition_rate",
    "noise_induced_wrong_switches",
    "unnecessary_revisions",
    "ignitions",
)


def switch_rows(clock: str, *, episodes: int, steps: int, seed_start: int) -> list[dict[str, Any]]:
    rows = []
    with _patched_brain_class(clocked(clock)):
        for episode in range(episodes):
            events = SwitchWorld.random_episode(seed=seed_start + episode, steps=steps)
            row = legacy_benchmark.run_sfa_episode(events)
            rows.append({"episode": episode, **{k: row[k] for k in SWITCH_METRICS}})
    return rows


def paired_summary(rows: list[dict[str, Any]], ref: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key in SWITCH_METRICS:
        pairs = [
            (a[key], b[key])
            for a, b in zip(rows, ref, strict=True)
            if a[key] is not None and b[key] is not None
        ]
        diffs = [a - b for a, b in pairs]
        out[key] = {
            "mean": mean(a for a, _ in pairs) if pairs else None,
            "mean_diff_vs_current": mean(diffs) if diffs else None,
            "n_pairs": len(pairs),
            "episodes_changed": sum(d != 0 for d in diffs),
        }
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--episodes", type=int, default=40)
    parser.add_argument("--steps", type=int, default=30)
    parser.add_argument("--seed-start", type=int, default=100)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)

    protocol = load_frozen_protocol()
    grids = {clock: defect_grid(clock, protocol) for clock in CLOCKS}
    switch = {
        clock: switch_rows(
            clock, episodes=args.episodes, steps=args.steps, seed_start=args.seed_start
        )
        for clock in CLOCKS
    }
    summary = {
        "status": "EXPLORATORY / NON_EVIDENTIARY",
        "defect": {c: defect_metrics(grids[c], grids["evaluation"]) for c in CLOCKS},
        "switchworld": {
            "episodes": args.episodes,
            "steps": args.steps,
            "seed_start": args.seed_start,
            **{c: paired_summary(switch[c], switch["evaluation"]) for c in CLOCKS},
        },
    }
    for clock in CLOCKS:
        with (args.output / f"defect_grid_{clock}.jsonl").open("wb") as handle:
            for row in grids[clock]:
                handle.write(event_clock.canonical(row))
        with (args.output / f"switchworld_{clock}.jsonl").open("wb") as handle:
            for row in switch[clock]:
                handle.write(event_clock.canonical(row))
    (args.output / "summary.json").write_bytes(event_clock.canonical(summary))
    print(json.dumps(summary, indent=1, sort_keys=True))


if __name__ == "__main__":
    main()
