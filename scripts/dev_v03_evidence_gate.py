"""v0.3 gate: evaluation-count vs opt-in evidence stability (C14, C15, #166-type controls).

Pre-registration: docs/research/ignition_f3b_confirmation_and_v03_prereg_20261216.md (section C).
C15 here is a gate-only comparison with neutral heads; it does not reproduce learned C15 results.
"""

from __future__ import annotations

import argparse
import copy
import importlib.util
import json
from pathlib import Path
from typing import Any

from sparkbrain.v03_seed import EvidenceContribution, SensorySample, V03ReferenceLoop
from sparkbrain.v03_seed.coalition import (
    C14_BOUNDED_MODE,
    CoalitionGate,
    CoalitionGateConfig,
)
from sparkbrain.v03_seed.evidence_gate import EvidenceStabilityCoalitionGate
from sparkbrain.v03_seed.revision import (
    BELIEF_ORDER,
    RevisionController,
    RevisionHeadOutput,
    RevisionObservation,
)
from sparkbrain.v03_seed.revision_worlds import C15_E1_ORACLE_ENTITY, build_full_fixture

ROOT = Path(__file__).resolve().parents[1]
C14_PROTOCOL = ROOT / "artifacts/v03/c14_coalition_gate/protocol.json"


def _c14_runner():
    spec = importlib.util.spec_from_file_location(
        "run_c14_coalition_gate", ROOT / "scripts/run_c14_coalition_gate.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


# ---------------------------------------------------------------- #166-type control U (process)
class _Interpreter:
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
        return (EvidenceContribution(
            evidence_id=spark.evidence_id, source_id=spark.source_id, belief_key=belief,
            time=spark.time, support=support, correlation_group=spark.correlation_group,
            object_key="obj",
        ),)


def _sample(index: int, source: str, feature: str) -> SensorySample:
    return SensorySample(sample_id=f"s{index}", time=10.0, source_id=source, modality="m",
                         values={feature: 1.0}, correlation_group=f"g-{source}")


def _gate(evidence: bool, config: CoalitionGateConfig | None = None) -> CoalitionGate:
    return EvidenceStabilityCoalitionGate(config) if evidence else CoalitionGate(config)


def control_unrelated(evidence: bool) -> list[dict[str, Any]]:
    rows = []
    for count in (0, 1, 2, 4):
        # Same gate configuration as the V03ReferenceLoop default.
        loop = V03ReferenceLoop(
            _Interpreter(0.0),
            coalition_gate=_gate(evidence, CoalitionGateConfig(ignition_threshold=1.2)),
        )
        samples = [_sample(0, "srcA", "a"), _sample(1, "srcB", "b")]
        samples += [_sample(10 + k, f"srcU{k}", f"u{k}") for k in range(count)]
        first = None
        for step, sample in enumerate(samples):
            result = loop.process(sample)
            if first is None and any(d.ignited and d.belief_key == "alpha"
                                     for d in result.decisions):
                first = step
        rows.append({"unrelated_count": count, "first_alpha_ignition_step": first})
    return rows


# ---------------------------------------------------------------- C14 + control R (settle)
def _decision(decision: Any) -> dict[str, Any]:
    return {"ignited": decision.ignited, "winner": decision.belief_key, "reason": decision.reason}


def c14_rows(evidence: bool) -> list[dict[str, Any]]:
    runner = _c14_runner()
    protocol = json.loads(C14_PROTOCOL.read_text(encoding="utf-8"))
    freeze = protocol["final_pre_execution_freeze"]
    seeds = protocol.get("seeds") or freeze.get("seeds") or protocol["seed_policy"]["seeds"]
    rows = []
    for seed in seeds:
        for case_id, spec in freeze["case_specs"].items():
            loop, _ = runner._build_loop(protocol=protocol, seed=seed, case_id=case_id,
                                         stage=spec["primary_stage"])
            if evidence:
                loop.coalition_gate = _gate(True)
            decisions = [
                _decision(loop.settle(now=float(spec["now"]), object_key=spec["entity_key"],
                                      activation_overrides=dict(spec["activation_overrides"]),
                                      gate_mode=C14_BOUNDED_MODE))
                for _ in range(2)
            ]
            primary = decisions[int(spec["primary_evaluation"]) - 1]
            expected = spec["expected_g1"]
            rows.append({
                "seed": seed, "case_id": case_id, "first": decisions[0], "second": decisions[1],
                "primary": primary, "expected": expected,
                "matches_expected_outcome": primary["ignited"] == expected["ignited"]
                and (not expected["ignited"] or primary["winner"] == expected["winner"]),
                "settle_once_equals_twice": decisions[0] == decisions[1],
            })
    return rows


# ---------------------------------------------------------------- C15 gate-only (neutral heads)
def _neutral_heads() -> RevisionHeadOutput:
    return RevisionHeadOutput({belief: 1.0 / 3.0 for belief in BELIEF_ORDER}, 1.0, 1.0, 1.0, 0.0)


def c15_rows(evidence: bool) -> list[dict[str, Any]]:
    rows = []
    for split in ("train", "dev", "test"):
        for episode in build_full_fixture(split):
            controller = RevisionController(gate=_gate(evidence))
            time = 5.0
            for stage in episode.context_stages:
                controller.process_stage(RevisionObservation(
                    entity_key=episode.entity_key, time=time, evidence=tuple(stage),
                    entity_condition=C15_E1_ORACLE_ENTITY, heads=_neutral_heads(),
                ), stage_role="context")
                time += 10.0
            for variant in episode.variants:
                branch = copy.deepcopy(controller)
                decision = branch.process_stage(RevisionObservation(
                    entity_key=episode.entity_key, time=time,
                    evidence=tuple(variant.assessment_deliveries),
                    entity_condition=C15_E1_ORACLE_ENTITY, heads=_neutral_heads(),
                ))
                rows.append({
                    "split": split, "episode_id": episode.episode_id,
                    "variant_id": variant.variant_id, "world": episode.world,
                    "sufficient": episode.sufficient_information,
                    "target_truth": episode.target_truth,
                    "transition_target": episode.transition_target,
                    "ignited": decision.ignited, "belief": decision.belief_key,
                    "reason": decision.reason,
                    "predicted_transition": str(decision.predicted_transition),
                })
    return rows


def c15_metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    sufficient = [r for r in rows if r["sufficient"]]
    insufficient = [r for r in rows if not r["sufficient"]]
    switching = [r for r in rows if r["transition_target"] in {"update", "recover"}]

    def rate(selected: list[dict[str, Any]], test) -> float | None:
        return sum(map(test, selected)) / len(selected) if selected else None

    return {
        "n": len(rows),
        "correct_on_sufficient": rate(
            sufficient, lambda r: r["ignited"] and r["belief"] == r["target_truth"]),
        "hold_on_insufficient": rate(insufficient, lambda r: not r["ignited"]),
        "switch_transition_match": rate(
            switching, lambda r: r["predicted_transition"] == r["transition_target"]),
        "n_sufficient": len(sufficient), "n_insufficient": len(insufficient),
        "n_switching": len(switching),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    summary: dict[str, Any] = {"status": "development"}
    for name, evidence in (("current", False), ("evidence", True)):
        c14 = c14_rows(evidence)
        c15 = c15_rows(evidence)
        summary[name] = {
            "control_U_process": control_unrelated(evidence),
            "c14": {
                "rows": len(c14),
                "matches_expected_outcome": sum(r["matches_expected_outcome"] for r in c14),
                "control_R_settle_once_equals_twice": sum(
                    r["settle_once_equals_twice"] for r in c14),
                "mismatched_cases": sorted({r["case_id"] for r in c14
                                            if not r["matches_expected_outcome"]}),
            },
            "c15_gate_only": c15_metrics(c15),
        }
        for label, rows in (("c14", c14), ("c15", c15)):
            with (args.output / f"{label}_{name}.jsonl").open("w", encoding="utf-8",
                                                               newline="\n") as handle:
                for row in rows:
                    handle.write(json.dumps(row, sort_keys=True) + "\n")
    text = json.dumps(summary, indent=1, sort_keys=True)
    (args.output / "summary.json").write_text(text + "\n", encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()
