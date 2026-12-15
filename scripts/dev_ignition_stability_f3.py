"""Development-only F3: evidence-count stability with an explicit echo-hysteresis term.

NON_EVIDENTIARY. ``src/`` is unchanged. Pre-registration:
docs/research/ignition_stability_redefinition_dev_20261216.md

Stability (same top) advances only when the triggering event records an external evidence ID
not yet credited to the current top. Optional factors restore one +1 per evaluation triggered by
a workspace broadcast (``count_echo``) or by evidence-free lateral inhibition
(``count_inhibition``). ``hysteresis`` routes broadcast-triggered evaluations into a separate
``echo`` counter that adds ``0.06 * min(echo, 4)`` to the score but never satisfies the gate.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from sparkbrain.model import Coalition, EventKind, SparkKind

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import dev_ignition_clock_fix as base  # noqa: E402

HYSTERESIS_GAIN = 0.06
HYSTERESIS_CAP = 4


class F3SparkBrain(base.ClockedSparkBrain):
    count_echo = False
    count_inhibition = False
    count_competitor = False
    competitor_fresh = False  # F3c: one credit per (competitor, its latest external evidence)
    hysteresis = False

    def _process_event(self, event):  # type: ignore[no-untyped-def]
        self._f3_event = event
        super()._process_event(event)

    def _trigger(self) -> str:
        event = getattr(self, "_f3_event", None)
        if event is None:
            return "none"
        if getattr(self, "_clock_evidence_recorded", False):
            return "evidence"
        if event.kind is EventKind.BROADCAST:
            return "echo"
        if event.kind is EventKind.INHIBITION:
            source = self.sparks.get(event.source)
            target = self.sparks.get(event.target)
            if (
                event.strength < 0
                and source is not None
                and target is not None
                and source.kind is SparkKind.HYPOTHESIS
                and source.competition_group == target.competition_group
            ):
                return "competitor"
            return "inhibition"
        return "other"

    def _competitor_key(self) -> str | None:
        source = self.sparks[self._f3_event.source]
        records = [*source.supports.values(), *source.contradictions.values()]
        if not records:
            return None
        latest = max(records, key=lambda record: (record.time, record.evidence_id))
        return f"competitor:{source.id}:{latest.evidence_id}"

    def _evaluate_coalitions(self, now: float) -> None:
        credited: set[str] = self.__dict__.setdefault("_f3_credited", set())
        echo: dict[str, int] = self.__dict__.setdefault("_f3_echo", {})
        trigger = self._trigger()
        evidence_id = self._f3_event.evidence_id if trigger == "evidence" else None

        coalitions: list[Coalition] = []
        expired: list[str] = []
        for spark_id in sorted(self._active_hypotheses):
            spark = self.sparks[spark_id]
            self._touch(spark, now)
            if abs(spark.activation) < self.config.active_epsilon and not spark.supports:
                expired.append(spark_id)
                continue
            positive = self._live_records(spark.supports.values(), now)
            negative = self._live_records(spark.contradictions.values(), now)
            sources = {record.source for record, _ in positive}
            strength = sum(max(0.0, r.strength) * w for r, w in positive)
            contradiction = sum(abs(r.strength) * w for r, w in negative)
            coalitions.append(
                Coalition(
                    id=f"coalition:{spark.id}",
                    hypothesis_id=spark.id,
                    label=spark.label,
                    members=tuple(sorted({record.label for record, _ in positive})),
                    score=max(0.0, spark.activation)
                    + 0.08 * strength
                    + self.config.diversity_bonus * max(0, len(sources) - 1)
                    - self.config.contradiction_penalty * contradiction,
                    activation=spark.activation,
                    evidence_strength=strength,
                    diversity=len(sources),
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
            advance = False
            if trigger == "evidence":
                advance = evidence_id not in credited
                credited.add(evidence_id)
            elif trigger == "echo":
                advance = self.count_echo
                if self.hysteresis:
                    echo[top_id] = echo.get(top_id, 0) + 1
            elif trigger == "inhibition":
                advance = self.count_inhibition
            elif trigger == "competitor":
                advance = self.count_inhibition or self.count_competitor
                if advance and self.competitor_fresh and not self.count_inhibition:
                    key = self._competitor_key()
                    advance = key is not None and key not in credited
                    if advance:
                        credited.add(key)
            if advance:
                self._stability[top_id] += 1
        else:
            for hypothesis_id in list(self._stability):
                self._stability[hypothesis_id] = max(0, self._stability[hypothesis_id] - 1)
            if self._last_top_hypothesis is not None:
                echo[self._last_top_hypothesis] = 0
            self._stability[top_id] = 1
            self._last_top_hypothesis = top_id
            credited.clear()
            if evidence_id is not None:
                credited.add(evidence_id)

        enriched = []
        for c in coalitions:
            stability = self._stability[c.hypothesis_id]
            score = c.score + self.config.temporal_coherence_bonus * min(stability, 4)
            if self.hysteresis:
                score += HYSTERESIS_GAIN * min(echo.get(c.hypothesis_id, 0), HYSTERESIS_CAP)
            enriched.append(
                Coalition(
                    id=c.id,
                    hypothesis_id=c.hypothesis_id,
                    label=c.label,
                    members=c.members,
                    score=score,
                    activation=c.activation,
                    evidence_strength=c.evidence_strength,
                    diversity=c.diversity,
                    stability=stability,
                    contradiction=c.contradiction,
                )
            )
        enriched.sort(key=lambda coalition: coalition.score, reverse=True)
        self.last_coalitions = enriched
        self._maybe_ignite(now, enriched)


def f3(
    *,
    echo: bool = False,
    inhibition: bool = False,
    hysteresis: bool = False,
    competitor: bool = False,
    fresh: bool = False,
) -> type:
    name = "F3c" if fresh else "F3b" if competitor else "F3"
    name += ("+E" if echo else "") + ("+I" if inhibition else "")
    name += "H" if hysteresis else ""
    attributes = {
        "count_echo": echo,
        "count_inhibition": inhibition,
        "count_competitor": competitor or fresh,
        "competitor_fresh": fresh,
        "hysteresis": hysteresis,
    }
    return type(name, (F3SparkBrain,), attributes)


ARMS: dict[str, type] = {
    "current": base.clocked("evaluation"),
    "F1": base.clocked("evidence"),
    "F3": f3(),
    "F3+E": f3(echo=True),
    "F3+I": f3(inhibition=True),
    "F3+E+I": f3(echo=True, inhibition=True),
    "F3H": f3(hysteresis=True),
}

# Post-hoc F3b (preregistered in section 3 of the memo); measured only on seeds 2000-2079.
ARMS_F3B: dict[str, type] = {
    "current": ARMS["current"],
    "F1": ARMS["F1"],
    "F3+I": ARMS["F3+I"],
    "F3b": f3(competitor=True),
    "F3b+E": f3(competitor=True, echo=True),
}


class _inhibition_padding:
    """Supplementary grid: padding events delivered as zero-strength INHIBITION."""

    def __enter__(self) -> None:
        self.saved = base.event_clock.input_stream

        def stream(cell: dict[str, Any], protocol: dict[str, Any]) -> list[dict[str, Any]]:
            rows = self.saved(cell, protocol)
            for row in rows:
                if row["phase"] == "padding" and row["kind"] == "propagation":
                    row["kind"] = "inhibition"
            return rows

        base.event_clock.input_stream = stream

    def __exit__(self, *exc: object) -> None:
        base.event_clock.input_stream = self.saved


def grid(cls: type, protocol: dict[str, Any], *, inhibition: bool = False) -> list[dict]:
    cells = base.event_clock.cells(protocol)
    with base._patched_brain_class(cls):
        if inhibition:
            with _inhibition_padding():
                return [base.event_clock.run_episode(c, protocol) for c in cells]
        return [base.event_clock.run_episode(c, protocol) for c in cells]


def switch(cls: type, *, episodes: int, steps: int, seed_start: int) -> list[dict[str, Any]]:
    rows = []
    with base._patched_brain_class(cls):
        for episode in range(episodes):
            events = base.SwitchWorld.random_episode(seed=seed_start + episode, steps=steps)
            row = base.legacy_benchmark.run_sfa_episode(events)
            rows.append({"episode": episode, **{k: row[k] for k in base.SWITCH_METRICS}})
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--round", choices=("f3", "f3b"), default="f3")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    protocol = base.load_frozen_protocol()
    reference = grid(ARMS["current"], protocol)
    summary: dict[str, Any] = {"status": "EXPLORATORY / NON_EVIDENTIARY", "defect": {}}
    if args.round == "f3":
        arms, seed_sets = ARMS, {"confirm_1000": (80, 30, 1000), "dev_100": (40, 30, 100)}
    else:
        arms, seed_sets = ARMS_F3B, {"confirm_2000": (80, 30, 2000)}
    switch_rows: dict[str, dict[str, list]] = {key: {} for key in seed_sets}
    for name, cls in arms.items():
        rows = grid(cls, protocol)
        inh = grid(cls, protocol, inhibition=True)
        metrics = base.defect_metrics(rows, reference)
        metrics["P1_inh_padding_induced_first_ignitions"] = sum(
            bool(r["metrics"]["post_padding_first_ignition"]) for r in inh
        )
        summary["defect"][name] = metrics
        for key, (episodes, steps, seed_start) in seed_sets.items():
            switch_rows[key][name] = switch(
                cls, episodes=episodes, steps=steps, seed_start=seed_start
            )
    for key in seed_sets:
        ref = switch_rows[key]["current"]
        f1 = switch_rows[key]["F1"]
        summary[key] = {
            name: {
                "vs_current": base.paired_summary(rows, ref),
                "vs_F1": base.paired_summary(rows, f1),
            }
            for name, rows in switch_rows[key].items()
        }
        for name, rows in switch_rows[key].items():
            path = args.output / f"switchworld_{key}_{name}.jsonl"
            with path.open("wb") as handle:
                for row in rows:
                    handle.write(base.event_clock.canonical(row))
    (args.output / "summary.json").write_bytes(base.event_clock.canonical(summary))
    print(json.dumps(summary["defect"], indent=1))


if __name__ == "__main__":
    main()
