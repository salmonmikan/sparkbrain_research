from __future__ import annotations

import pytest

from sparkbrain.v03_seed import (
    CoalitionGate,
    EvidenceLedger,
    EvidenceRecord,
    derive_evidence_id,
)
from sparkbrain.v03_seed.coalition import C14_BOUNDED_MODE, LEGACY_MODE
from sparkbrain.v03_seed.evidence_gate import (
    C14_EVIDENCE_MODE,
    LEGACY_EVIDENCE_MODE,
    EvidenceStabilityCoalitionGate,
)


def activations() -> dict[tuple[str, str], float]:
    return {("object-a", "hypothesis-alpha"): 0.72, ("object-a", "hypothesis-beta"): 0.28}


def add_record(
    ledger: EvidenceLedger,
    role: str,
    *,
    hypothesis: str = "hypothesis-alpha",
    strength: float = 1.0,
    source: str | None = None,
    group: str | None = None,
) -> None:
    sample_id, spark_id = f"sample:{role}", f"spark:{role}"
    ledger.register_sample(sample_id)
    ledger.register_spark(spark_id, (sample_id,))
    ledger.add(EvidenceRecord(
        evidence_id=derive_evidence_id(
            spark_evidence_id=f"spark-evidence:{role}", hypothesis_id=hypothesis,
            polarity="support",
        ),
        source_id=source or f"source:{role}", entity_key="object-a", hypothesis_id=hypothesis,
        time=10.0, polarity="support", strength=strength,
        correlation_group=group or f"group:{role}", parent_spark_ids=(spark_id,),
    ))


def _ledger(*, unrelated: int = 0) -> EvidenceLedger:
    ledger = EvidenceLedger()
    add_record(ledger, "alpha-a", source="source-a", group="group-a")
    add_record(ledger, "alpha-b", source="source-b", group="group-b")
    for index in range(unrelated):
        add_record(ledger, f"gamma-{index}", hypothesis="hypothesis-beta", strength=0.0)
    return ledger


@pytest.mark.parametrize("mode", [C14_BOUNDED_MODE, LEGACY_MODE])
def test_default_modes_still_count_same_time_reevaluations(mode: str) -> None:
    gate = CoalitionGate()
    ledger = _ledger()
    first = gate.evaluate(activations(), ledger, now=10.0, mode=mode)
    second = gate.evaluate(activations(), ledger, now=10.0, mode=mode)
    assert first.coalitions[0].stability == 1
    assert second.coalitions[0].stability == 2


@pytest.mark.parametrize("mode", [C14_EVIDENCE_MODE, LEGACY_EVIDENCE_MODE])
def test_evidence_modes_are_idempotent_and_ignore_zero_strength_evidence(mode: str) -> None:
    gate = EvidenceStabilityCoalitionGate(evidence_stability=False)
    ledger = _ledger(unrelated=2)
    decisions = [gate.evaluate(activations(), ledger, now=10.0, mode=mode) for _ in range(3)]
    assert len({(d.ignited, d.belief_key, d.reason, d.score) for d in decisions}) == 1
    stability = {c.belief_key: c.stability for c in decisions[0].coalitions}
    assert stability == {"hypothesis-alpha": 2, "hypothesis-beta": 0}
    assert gate._stability == {} and gate._c14_stability == {}


@pytest.mark.parametrize(
    ("base", "explicit"),
    [(LEGACY_MODE, LEGACY_EVIDENCE_MODE), (C14_BOUNDED_MODE, C14_EVIDENCE_MODE)],
)
def test_plugged_in_gate_uses_evidence_stability_for_base_modes(base: str, explicit: str) -> None:
    ledger = _ledger(unrelated=2)
    plugged = EvidenceStabilityCoalitionGate()
    by_base = [plugged.evaluate(activations(), ledger, now=10.0, mode=base) for _ in range(2)]
    by_name = EvidenceStabilityCoalitionGate(evidence_stability=False).evaluate(
        activations(), ledger, now=10.0, mode=explicit
    )
    assert by_base[0] == by_base[1] == by_name


@pytest.mark.parametrize("mode", [C14_BOUNDED_MODE, LEGACY_MODE])
def test_subclass_without_evidence_stability_matches_default_gate(mode: str) -> None:
    ledger = _ledger(unrelated=2)
    plain, sub = CoalitionGate(), EvidenceStabilityCoalitionGate(evidence_stability=False)
    for _ in range(3):
        assert sub.evaluate(activations(), ledger, now=10.0, mode=mode) == plain.evaluate(
            activations(), ledger, now=10.0, mode=mode
        )
