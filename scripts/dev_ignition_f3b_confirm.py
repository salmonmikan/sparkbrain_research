"""F3b/F3c confirmation.

Pre-registration: docs/research/ignition_f3b_confirmation_and_v03_prereg_20261216.md

Defect grid (#166, plus INHIBITION padding), a new repeated-competitor grid, and SwitchWorld on
unused seeds 3000-3079. Development subclasses only.
"""

from __future__ import annotations

import argparse
import itertools
import json
import sys
from pathlib import Path
from typing import Any

from sparkbrain.model import BrainConfig, EventKind, Spark, SparkKind

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import dev_ignition_stability_f3 as f3mod  # noqa: E402

base = f3mod.base

ARMS: dict[str, type] = {
    "current": f3mod.ARMS["current"],
    "F3b": f3mod.ARMS_F3B["F3b"],
    "F3c": f3mod.f3(fresh=True),
}

COMPETITOR_AXES = {
    "strength": (0.43, 0.6),
    "sources": (1, 2),
    "stability": (1, 2, 4),
    "bonus": (0.0, 0.06),
    "gap": (0.0, 0.01, 1.0),
    "pulses": (0, 1, 2, 4),
    "group": ("same", "other"),
}


# Post-hoc supplement: the preregistered gaps never let the competitor re-fire while the target
# was still ignitable (refractory period 0.15), so these gaps exercise repeated firing.
SUPPLEMENT_GAPS = (0.2, 0.3, 0.5)
# Pulses of 1.0 let the competitor overtake the target; 0.55 is just above its 0.5 threshold.
WEAK_PULSE = 0.55


def competitor_cells(gaps: tuple[float, ...] | None = None) -> list[dict[str, Any]]:
    axes = dict(COMPETITOR_AXES)
    if gaps is not None:
        axes["gap"] = gaps
    names = tuple(axes)
    return [dict(zip(names, values, strict=True))
            for values in itertools.product(*axes.values())]


def run_competitor_cell(
    cls: type, cell: dict[str, Any], *, pulse_strength: float = 1.0
) -> dict[str, Any]:
    brain = cls(BrainConfig(random_seed=7, stability_evaluations=cell["stability"],
                            temporal_coherence_bonus=cell["bonus"]))
    same = cell["group"] == "same"
    brain.add_spark(Spark(id="target", label="target", kind=SparkKind.HYPOTHESIS,
                          organ="hypothesis", competition_group="identity",
                          threshold=100.0, base_threshold=100.0, decay_tau=2.5))
    brain.add_spark(Spark(id="competitor", label="competitor", kind=SparkKind.HYPOTHESIS,
                          organ="hypothesis",
                          competition_group="identity" if same else "elsewhere",
                          threshold=0.5, base_threshold=0.5, decay_tau=2.5))
    if same:
        brain.add_soft_competition(["target", "competitor"], weight=-0.16)
    inputs = []
    for index, time in enumerate((0.0, 0.01)):
        inputs.append(("evidence", dict(
            time=time, kind=EventKind.STIMULUS, source="external", target="target",
            strength=cell["strength"], priority=0, evidence_id=f"genuine:{index}",
            evidence_label=f"observation:{index}",
            metadata={"origin_kind": "external", "sensor": f"sensor:{index % cell['sources']}"},
        )))
    for k in range(1, cell["pulses"] + 1):
        inputs.append(("pulse", dict(
            time=0.01 + cell["gap"] * k, kind=EventKind.PROPAGATION, source="internal_drive",
            target="competitor", strength=pulse_strength, priority=10,
            metadata={"origin_kind": "internal"},
        )))
    first = None
    for phase, event in inputs:
        before = len(brain.ignitions)
        # Lateral inhibition has a 0.01 delay; same-time pulses run at the current clock.
        event = {**event, "time": max(event["time"], brain.time)}
        brain.schedule(**event)
        brain.run()
        new = [i for i in brain.ignitions[before:] if i.hypothesis_id == "target"]
        if new and first is None:
            first = {"phase": phase, "time": new[0].time}
    return {
        "cell": cell,
        "first_target_ignition": first,
        "target_stability": brain._stability.get("target", 0),
        "competitor_fires": brain.sparks["competitor"].fired_count,
    }


def competitor_metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def pulse_first(row: dict[str, Any]) -> bool:
        first = row["first_target_ignition"]
        return bool(first and first["phase"] == "pulse")

    same = [r for r in rows if r["cell"]["group"] == "same"]
    other = [r for r in rows if r["cell"]["group"] == "other"]
    return {
        "P1_comp_same_group": sum(pulse_first(r) for r in same),
        "P1_comp_other_group_control": sum(pulse_first(r) for r in other),
        "cells": len(rows),
        "competitor_fired_cells": sum(r["competitor_fires"] > 0 for r in rows),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    protocol = base.load_frozen_protocol()
    reference = f3mod.grid(ARMS["current"], protocol)
    summary: dict[str, Any] = {"status": "development", "defect": {}, "competitor": {}}
    switch: dict[str, list[dict[str, Any]]] = {}
    for name, cls in ARMS.items():
        metrics = base.defect_metrics(f3mod.grid(cls, protocol), reference)
        metrics["P1_inh_padding_induced_first_ignitions"] = sum(
            bool(r["metrics"]["post_padding_first_ignition"])
            for r in f3mod.grid(cls, protocol, inhibition=True)
        )
        summary["defect"][name] = metrics
        comp_rows = [run_competitor_cell(cls, cell) for cell in competitor_cells()]
        summary["competitor"][name] = competitor_metrics(comp_rows)
        with (args.output / f"competitor_grid_{name}.jsonl").open("wb") as handle:
            for row in comp_rows:
                handle.write(base.event_clock.canonical(row))
        supplement = [run_competitor_cell(cls, c) for c in competitor_cells(SUPPLEMENT_GAPS)]
        summary.setdefault("competitor_supplement_posthoc", {})[name] = {
            **competitor_metrics(supplement),
            "max_competitor_fires": max(r["competitor_fires"] for r in supplement),
        }
        with (args.output / f"competitor_supplement_{name}.jsonl").open("wb") as handle:
            for row in supplement:
                handle.write(base.event_clock.canonical(row))
        weak = [
            run_competitor_cell(cls, c, pulse_strength=WEAK_PULSE)
            for c in competitor_cells(SUPPLEMENT_GAPS)
        ]
        summary.setdefault("competitor_weak_pulse_posthoc", {})[name] = {
            **competitor_metrics(weak),
            "max_competitor_fires": max(r["competitor_fires"] for r in weak),
        }
        with (args.output / f"competitor_weak_pulse_{name}.jsonl").open("wb") as handle:
            for row in weak:
                handle.write(base.event_clock.canonical(row))
        switch[name] = f3mod.switch(cls, episodes=80, steps=30, seed_start=3000)
        with (args.output / f"switchworld_confirm_3000_{name}.jsonl").open("wb") as handle:
            for row in switch[name]:
                handle.write(base.event_clock.canonical(row))
    summary["switchworld_confirm_3000"] = {
        name: base.paired_summary(rows, switch["current"]) for name, rows in switch.items()
    }
    (args.output / "summary.json").write_bytes(base.event_clock.canonical(summary))
    keys = ("competitor", "competitor_supplement_posthoc", "competitor_weak_pulse_posthoc")
    print(json.dumps({k: summary[k] for k in keys}, indent=1))


if __name__ == "__main__":
    main()
