"""Opt-in evidence-stability Coalition gate for v0.3 (PR #166 follow-up).

In the default ``CoalitionGate`` the stability of the top candidate counts how many times
the gate has been evaluated with an unchanged top, so repeated or unrelated evaluations
can advance it. ``EvidenceStabilityCoalitionGate`` instead sets each candidate's stability
to the number of distinct active, nonzero supporting evidence IDs, and keeps no
evaluation-count state: evaluating it again at the same time gives the same decision.

It is a subclass so that ``coalition.py`` (bound by the frozen G0/M1 execution objects)
stays unchanged. Plug it in through ``V03ReferenceLoop(coalition_gate=...)`` or
``RevisionController(gate=...)``. The base modes then use evidence stability; the explicit
mode names below select it per call regardless of ``evidence_stability``.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import replace

from .coalition import (
    _C14_WEIGHTS,
    C14_BOUNDED_MODE,
    LEGACY_MODE,
    CoalitionGate,
    CoalitionGateConfig,
    decide_c14,
)
from .contracts import CoalitionState, IgnitionDecision
from .evidence import EvidenceLedger

C14_EVIDENCE_MODE = "c14_evidence_v1"
LEGACY_EVIDENCE_MODE = "legacy_evidence_v1"
EVIDENCE_STABILITY_MODES = frozenset({C14_EVIDENCE_MODE, LEGACY_EVIDENCE_MODE})
_BASE_MODE = {C14_EVIDENCE_MODE: C14_BOUNDED_MODE, LEGACY_EVIDENCE_MODE: LEGACY_MODE}


class EvidenceStabilityCoalitionGate(CoalitionGate):
    """CoalitionGate whose stability is the count of supporting evidence IDs."""

    def __init__(
        self, config: CoalitionGateConfig | None = None, *, evidence_stability: bool = True
    ) -> None:
        super().__init__(config)
        self.evidence_stability = evidence_stability

    def evaluate(
        self,
        activations: Mapping[tuple[str | None, str], float],
        ledger: EvidenceLedger,
        *,
        now: float,
        mode: str = LEGACY_MODE,
    ) -> IgnitionDecision:
        if mode in _BASE_MODE:
            base_mode, use_evidence = _BASE_MODE[mode], True
        else:
            base_mode, use_evidence = mode, self.evidence_stability
        if not use_evidence or base_mode not in {LEGACY_MODE, C14_BOUNDED_MODE}:
            return super().evaluate(activations, ledger, now=now, mode=base_mode)
        saved = (
            self._last_top,
            self._last_top_signature,
            dict(self._stability),
            self._c14_signatures,
            self._c14_stability,
        )
        try:
            decision = super().evaluate(activations, ledger, now=now, mode=base_mode)
        finally:
            (
                self._last_top,
                self._last_top_signature,
                self._stability,
                self._c14_signatures,
                self._c14_stability,
            ) = saved
        if not decision.coalitions:
            return decision
        if base_mode == C14_BOUNDED_MODE:
            return self._rescore_c14(decision, ledger)
        return self._redecide_legacy(decision, ledger)

    @staticmethod
    def _evidence_count(ledger: EvidenceLedger, support_ids: tuple[str, ...]) -> int:
        return sum(1 for item in set(support_ids) if ledger.resolve(item).strength > 0)

    def _redecide_legacy(
        self, decision: IgnitionDecision, ledger: EvidenceLedger
    ) -> IgnitionDecision:
        # Stability does not enter the legacy score, so order, score and margin are kept;
        # only the condition chain of CoalitionGate._evaluate_legacy is re-run.
        updated = tuple(
            replace(item, stability=self._evidence_count(ledger, item.support_ids))
            for item in decision.coalitions
        )
        top = updated[0]
        margin = decision.margin
        conditions = (
            (top.score >= self.config.ignition_threshold, "score_below_threshold"),
            (margin >= self.config.ignition_margin, "margin_below_threshold"),
            (top.source_count >= self.config.minimum_sources, "insufficient_sources"),
            (
                top.independent_group_count >= self.config.minimum_independent_groups,
                "insufficient_independent_groups",
            ),
            (top.evidence_count >= self.config.minimum_evidence, "insufficient_evidence"),
            (top.stability >= self.config.stability_steps, "insufficient_stability"),
        )
        for passed, reason in conditions:
            if not passed:
                return IgnitionDecision(False, None, None, top.score, margin, reason, updated)
        return IgnitionDecision(
            True, top.belief_key, top.object_key, top.score, margin, "ignited", updated
        )

    def _rescore_c14(self, decision: IgnitionDecision, ledger: EvidenceLedger) -> IgnitionDecision:
        rescored: list[CoalitionState] = []
        for item in decision.coalitions:
            stability = self._evidence_count(ledger, item.support_ids)
            normalized = min(stability / 2.0, 1.0)
            weighted = _C14_WEIGHTS["temporal_stability"] * normalized
            # Same term order as CoalitionGate._evaluate_c14, so the sum is bit-identical.
            score = sum(
                (
                    item.weighted_activation,
                    item.weighted_support,
                    item.weighted_source_diversity,
                    item.weighted_group_diversity,
                    weighted,
                    item.weighted_recency,
                    item.weighted_contradiction,
                    item.weighted_redundancy,
                )
            )
            if not math.isfinite(score):
                raise ValueError("C14 evidence-stability score must be finite")
            rescored.append(
                replace(
                    item,
                    stability=stability,
                    normalized_stability=normalized,
                    weighted_stability=weighted,
                    score=score,
                )
            )
        rescored.sort(key=lambda item: (-item.score, item.object_key or "", item.belief_key))
        return decide_c14(tuple(rescored))
