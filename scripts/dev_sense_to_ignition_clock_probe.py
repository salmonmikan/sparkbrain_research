"""Development-only: does the #166 stability-clock defect appear on the #212 touch path?

NON_EVIDENTIARY. Replays the saved readout probabilities of
``artifacts/exploratory/sense_to_ignition_dev/raw_rows.jsonl.gz`` (#212) through the same
fixed decision engine (``scripts/exploratory_assembly_decision.py``), once with the default
``stability_clock="evaluation"`` and once with the opt-in ``"evidence_competition"`` (F3b),
and adds probe events that carry no new evidence:

- ``reeval1`` / ``reeval3``: 1 or 3 zero-strength, evidence-free events to a hypothesis at the
  same engine time, every episode (same-time re-evaluation / irrelevant input).
- ``pure1`` / ``pure3``: the same probe events, but they only re-run the Coalition evaluation
  (no activation touch, so a spark that already sits above threshold cannot fire on them).
  ``reeval*`` minus ``pure*`` isolates the second channel: a zero-strength touch can fire an
  above-threshold hypothesis, which the stability clock does not govern.
- ``split2``: every evidence event is split into two half-strength events with distinct
  evidence IDs (same total input, finer evidence granularity). This one *does* add evidence
  IDs, so it is expected to move both clocks; it measures granularity sensitivity.

A clock is free of the #166 stability-counter defect on this path when ``pure*`` leaves
every decision unchanged.
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

from sparkbrain.engine import SparkBrain
from sparkbrain.model import BrainConfig, EventKind, Spark, SparkKind

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import exploratory_assembly_decision as ead  # noqa: E402

RAW = ROOT / "artifacts/exploratory/sense_to_ignition_dev/raw_rows.jsonl.gz"
CLOCKS = ("evaluation", "evidence_competition")
PROBES = ("base", "reeval1", "reeval3", "pure1", "pure3", "split2")
# #212 reads the engine labels motif_x / motif_y as forward / backward.
RENAME = {"motif_x": "forward", "motif_y": "backward"}


class ProbeSparkBrain(SparkBrain):
    """SparkBrain where events from source ``pure`` only re-run the Coalition evaluation."""

    def _process_event(self, event):  # type: ignore[no-untyped-def]
        if event.source != "pure":
            super()._process_event(event)
            return
        self._stability_trigger = event
        self._stability_evidence_recorded = False
        self.stats.events_processed += 1
        self._evaluate_coalitions(event.time)


def build_engine(clock: str) -> SparkBrain:
    cfg = ead.PROTOCOL["engine"]
    brain = ProbeSparkBrain(BrainConfig(), stability_clock=clock)
    for label in ead.HYPOTHESES:
        brain.add_spark(
            Spark(
                id=f"hypothesis:{label}",
                label=label,
                kind=SparkKind.HYPOTHESIS,
                organ="hypothesis",
                threshold=cfg["hypothesis_threshold"],
                base_threshold=cfg["hypothesis_threshold"],
                decay_tau=cfg["hypothesis_decay_tau"],
                competition_group="regime",
                metadata={"post_fire_residual": cfg["post_fire_residual"]},
            )
        )
    brain.add_soft_competition(
        [f"hypothesis:{h}" for h in ead.HYPOTHESES], weight=cfg["competition_weight"]
    )
    return brain


def _evidence(brain: SparkBrain, t: float, i: int, label: str, strength: float, eid: str) -> None:
    brain.schedule(
        time=t,
        kind=EventKind.STIMULUS,
        source=f"obs:{i}",
        target=f"hypothesis:{label}",
        strength=strength,
        priority=0,
        evidence_id=eid,
        evidence_label=f"obs:{i}",
        metadata={"origin_kind": "external", "sensor": f"obs:{i}"},
    )


def replay(cell: list[dict[str, Any]], clock: str, probe: str) -> list[dict[str, Any]]:
    dt = ead.PROTOCOL["engine"]["episode_dt"]
    brain = build_engine(clock)
    out = []
    for i, row in enumerate(cell):
        t = i * dt
        events = ead.evidence_events(row["p_x"]) if row["emitted"] else None
        for label, strength in events or []:
            eid = f"obs:{i}:{label}"
            if probe == "split2":
                _evidence(brain, t, i, label, strength / 2, eid + ":a")
                _evidence(brain, t, i, label, strength / 2, eid + ":b")
            else:
                _evidence(brain, t, i, label, strength, eid)
        if probe.startswith(("reeval", "pure")):
            for k in range(int(probe[-1])):
                brain.schedule(
                    time=t,
                    kind=EventKind.STIMULUS,
                    source="pure" if probe.startswith("pure") else "probe",
                    target=f"hypothesis:{ead.HYPOTHESES[k % 2]}",
                    strength=0.0,
                    priority=1,
                    metadata={"origin_kind": "internal"},
                )
        before = len(brain.ignitions)
        brain.run()
        belief = RENAME.get(brain.belief_label, brain.belief_label)
        truth = row["truth"]
        out.append(
            {
                "episode": i,
                "truth": truth,
                "noise": row["noise"],
                "belief": belief,
                "decision": "withheld"
                if belief is None
                else ("correct" if belief == truth else "wrong"),
                "ignitions": len(brain.ignitions) - before,
            }
        )
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args()
    cells: dict[tuple, list[dict[str, Any]]] = defaultdict(list)
    with gzip.open(RAW, "rt", encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            cells[(r["arm"], r["stream"], r["seed"])].append(r)
    for v in cells.values():
        v.sort(key=lambda r: r["episode"])

    # Sanity: the default clock reproduces the saved #212 decisions exactly.
    mismatch = 0
    for cell in cells.values():
        rep = replay(cell, "evaluation", "base")
        mismatch += sum(a["belief"] != b["belief"] for a, b in zip(rep, cell, strict=True))

    agg: dict[str, Any] = {}
    for clock in CLOCKS:
        base = {k: replay(c, clock, "base") for k, c in cells.items()}
        for probe in PROBES:
            stats = defaultdict(lambda: defaultdict(float))
            for key, cell in cells.items():
                arm, stream, _ = key
                ref = base[key]
                rep = ref if probe == "base" else replay(cell, clock, probe)
                block = 12 if stream == "clean_long" else 6
                seq = [r for r in rep if not r["noise"]] if any(r["noise"] for r in rep) else rep
                lat = ead.correction_latencies(seq, block)
                s = stats[stream]
                s["cells"] += 1
                s["accuracy"] += sum(r["decision"] == "correct" for r in rep) / len(rep)
                s["withheld"] += sum(r["decision"] == "withheld" for r in rep) / len(rep)
                s["ignitions"] += sum(r["ignitions"] for r in rep)
                s["corr_latency"] += sum(lat) / len(lat) if lat else 0.0
                changed = sum(a["belief"] != b["belief"] for a, b in zip(rep, ref, strict=True))
                s["episodes_changed_vs_base"] += changed
                s["cells_changed_vs_base"] += 1 if changed else 0
            agg[f"{clock}/{probe}"] = {
                st: {
                    "accuracy": round(v["accuracy"] / v["cells"], 4),
                    "withheld": round(v["withheld"] / v["cells"], 4),
                    "ignitions_per_cell": round(v["ignitions"] / v["cells"], 3),
                    "corr_latency": round(v["corr_latency"] / v["cells"], 3),
                    "episodes_changed_vs_base": int(v["episodes_changed_vs_base"]),
                    "cells_changed_vs_base": int(v["cells_changed_vs_base"]),
                    "cells": int(v["cells"]),
                }
                for st, v in sorted(stats.items())
            }
    summary = {
        "status": "EXPLORATORY / NON_EVIDENTIARY",
        "source_rows": str(RAW.relative_to(ROOT)).replace("\\", "/"),
        "cells": len(cells),
        "sanity_default_clock_belief_mismatches_vs_saved": mismatch,
        "results": agg,
    }
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "summary.json").write_text(
        json.dumps(summary, indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps({"mismatch": mismatch, "cells": len(cells)}))


if __name__ == "__main__":
    main()
