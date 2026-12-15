"""Descriptive probes (no pass/fail) for the #166 follow-up: v0.3 reference loop and M1.

NON_EVIDENTIARY development exploration. See docs/research/ignition_event_clock_fix_dev_20261215.md.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from sparkbrain.system_build import (
    DeterministicM1World,
    IntegratedM1Pilot,
    M1Observation,
    M1OutcomeReceipt,
)
from sparkbrain.v03_seed import EvidenceContribution, SensorySample, V03ReferenceLoop


class _ProbeInterpreter:
    """Features a/b support alpha; features u<k> touch an unrelated hypothesis gamma."""

    def __init__(self, unrelated_support: float) -> None:
        self.unrelated_support = unrelated_support

    def interpret(self, spark: Any) -> tuple[EvidenceContribution, ...]:
        feature = spark.feature_id.split(":", 1)[1]
        if feature in {"a", "b"}:
            belief, support = "alpha", 0.9
        elif feature.startswith("u"):
            belief, support = "gamma", self.unrelated_support
        else:
            return ()
        return (
            EvidenceContribution(
                evidence_id=spark.evidence_id,
                source_id=spark.source_id,
                belief_key=belief,
                time=spark.time,
                support=support,
                correlation_group=spark.correlation_group,
                object_key="obj",
            ),
        )


def _sample(index: int, source: str, feature: str) -> SensorySample:
    return SensorySample(
        sample_id=f"s{index}",
        time=10.0,
        source_id=source,
        modality="m",
        values={feature: 1.0},
        correlation_group=f"g-{source}",
    )


def v03_probe() -> list[dict[str, Any]]:
    rows = []
    for unrelated_support in (0.0, 0.05):
        for count in (0, 1, 2, 4):
            loop = V03ReferenceLoop(_ProbeInterpreter(unrelated_support))
            samples = [_sample(0, "srcA", "a"), _sample(1, "srcB", "b")]
            samples += [_sample(10 + k, f"srcU{k}", f"u{k}") for k in range(count)]
            steps = []
            for sample in samples:
                result = loop.process(sample)
                steps.append(
                    [
                        {
                            "ignited": d.ignited,
                            "belief": d.belief_key,
                            "reason": d.reason,
                            "score": d.score,
                            "stability": {c.belief_key: c.stability for c in d.coalitions},
                            "alpha_support_ids": [
                                list(c.support_ids) for c in d.coalitions if c.belief_key == "alpha"
                            ],
                        }
                        for d in result.decisions
                    ]
                )
            first = next(
                (i for i, step in enumerate(steps) if any(d["ignited"] for d in step)), None
            )
            rows.append(
                {
                    "unrelated_support": unrelated_support,
                    "unrelated_count": count,
                    "first_ignition_step": first,
                    "first_ignition_phase": None
                    if first is None
                    else ("genuine" if first < 2 else "unrelated"),
                    "steps": steps,
                }
            )
    return rows


def _m1_run(count: int, signal: float, outcome: float, *, insert_after: int = 4, cycles: int = 16):
    pilot, world = IntegratedM1Pilot(), DeterministicM1World()
    decisions, inserted = [], []
    for index in range(cycles):
        observation = world.next_observation()
        action = pilot.observe(observation)
        decisions.append(action.decision)
        pilot.apply_outcome(world.resolve(action))
        if index != insert_after - 1:
            continue
        for k in range(count):
            extra = M1Observation(f"unrelated-{k:03d}", index + 0.5, {"signal": signal}, (signal,))
            extra_action = pilot.observe(extra)
            try:
                receipt = M1OutcomeReceipt(f"r-unrelated-{k:03d}", extra.event_id, outcome)
                pilot.apply_outcome(receipt)
                inserted.append([extra_action.decision, "accepted"])
            except RuntimeError as error:
                inserted.append([extra_action.decision, f"rejected: {error}"])
                return decisions, inserted, "stopped_pending_outcome"
    return decisions, inserted, "completed"


def m1_probe() -> list[dict[str, Any]]:
    baseline, _, _ = _m1_run(0, 0.0, 0.0)
    rows = []
    for signal, outcome in ((5.0, 0.0), (5.0, 0.8), (0.2, 0.0), (0.0, 0.8), (0.45, -0.8)):
        for count in (1, 4, 16):
            decisions, inserted, status = _m1_run(count, signal, outcome)
            rows.append(
                {
                    "inserted_signal": signal,
                    "inserted_outcome": outcome,
                    "inserted_count": count,
                    "status": status,
                    "compared_decisions": len(decisions),
                    "decision_differences": [
                        [i, a, b]
                        for i, (a, b) in enumerate(zip(baseline, decisions, strict=False))
                        if a != b
                    ],
                    "inserted": inserted,
                }
            )
    return [{"baseline_decisions": baseline}, *rows]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    result = {"status": "EXPLORATORY / NON_EVIDENTIARY", "v03": v03_probe(), "m1": m1_probe()}
    text = json.dumps(result, sort_keys=True, indent=1, allow_nan=False) + "\n"
    (args.output / "probes.json").write_bytes(text.encode())
    for row in result["v03"]:
        print("v03", row["unrelated_support"], row["unrelated_count"], row["first_ignition_phase"])
    for row in result["m1"][1:]:
        print(
            "m1", row["inserted_signal"], row["inserted_outcome"], row["inserted_count"],
            row["status"], row["decision_differences"],
        )


if __name__ == "__main__":
    main()
