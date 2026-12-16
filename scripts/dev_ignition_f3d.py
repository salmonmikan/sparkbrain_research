"""F3d-F3f: evidence-gated top change, firing and re-ignition (development only).

NON_EVIDENTIARY. Pre-registration: docs/research/ignition_f3d_prereg_20261217.md.
The candidates are subclasses of ``SparkBrain(stability_clock="evidence_competition")`` (F3b);
``src/`` is not modified.

- F3d: the top-change bookkeeping (reset the new top's stability to 1, decrement the others)
  runs only on evaluations where F3b may step (new external evidence ID, or negative lateral
  inhibition from a hypothesis of the same competition group).
- F3e: F3d + a Spark fires only on an input with positive strength.
- F3f: F3e + re-igniting the hypothesis that ignited last needs an evaluation that recorded
  new external evidence. Switching to another hypothesis is unchanged.
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

from sparkbrain.engine import STABILITY_CLOCK_EVIDENCE_COMPETITION, SparkBrain
from sparkbrain.model import BrainConfig, EventKind, SparkKind

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import dev_ignition_stability_f3 as f3  # noqa: E402
import dev_sense_to_ignition_clock_probe as probe  # noqa: E402

PROBES = ("pure1", "pure3", "reeval1", "reeval3")


class _MatchesAnyTop:
    """Stand-in for ``_last_top_hypothesis`` that equals every hypothesis ID."""

    def __eq__(self, other: object) -> bool:
        return True

    __hash__ = None  # type: ignore[assignment]


class F3dMixin:
    def _step_would_be_allowed(self) -> bool:
        event = self._stability_trigger
        if event is None:
            return False
        if self._stability_evidence_recorded and event.evidence_id:
            return event.evidence_id not in self._stability_credited
        if event.kind is EventKind.INHIBITION and event.strength < 0:
            source = self.sparks.get(event.source)
            target = self.sparks.get(event.target) if event.target is not None else None
            return (
                source is not None
                and target is not None
                and source.kind is SparkKind.HYPOTHESIS
                and source.competition_group == target.competition_group
            )
        return False

    def _evaluate_coalitions(self, now: float) -> None:
        if self._step_would_be_allowed():
            super()._evaluate_coalitions(now)
            return
        # No evidence: keep the current top and stability. The same-top branch then runs,
        # and F3b refuses the step, so neither the counter nor the top changes.
        saved = self._last_top_hypothesis
        self._last_top_hypothesis = _MatchesAnyTop()
        try:
            super()._evaluate_coalitions(now)
        finally:
            self._last_top_hypothesis = saved


class F3eMixin(F3dMixin):
    def _fire(self, spark, event):  # type: ignore[no-untyped-def]
        if event.strength <= 0:
            return False
        return super()._fire(spark, event)


class F3fMixin(F3eMixin):
    def _maybe_ignite(self, now, coalitions):  # type: ignore[no-untyped-def]
        if coalitions and coalitions[0].hypothesis_id == self._last_ignition_hypothesis:
            event = self._stability_trigger
            if not (self._stability_evidence_recorded and event is not None and event.evidence_id):
                return
        super()._maybe_ignite(now, coalitions)


def _engine(mixin: type | None, base: type, name: str) -> type:
    bases = (mixin, base) if mixin is not None else (base,)

    def __init__(self, config: BrainConfig | None = None, **kwargs: Any) -> None:
        kwargs.setdefault("stability_clock", STABILITY_CLOCK_EVIDENCE_COMPETITION)
        base.__init__(self, config, **kwargs)

    return type(name, bases, {"__init__": __init__})


MIXINS = {"F3b": None, "F3d": F3dMixin, "F3e": F3eMixin, "F3f": F3fMixin}


class _Current(SparkBrain):
    pass


def run_212() -> dict[str, Any]:
    cells: dict[tuple, list[dict[str, Any]]] = defaultdict(list)
    with gzip.open(probe.RAW, "rt", encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            cells[(r["arm"], r["stream"], r["seed"])].append(r)
    for v in cells.values():
        v.sort(key=lambda r: r["episode"])
    saved = probe.ProbeSparkBrain
    out: dict[str, Any] = {}
    try:
        for name, mixin in {"current": None, **MIXINS}.items():
            if name == "current":
                probe.ProbeSparkBrain = saved
                clock = "evaluation"
            else:
                probe.ProbeSparkBrain = _engine(mixin, saved, f"{name}Probe")
                clock = STABILITY_CLOCK_EVIDENCE_COMPETITION
            per: dict[str, Any] = {"base": defaultdict(lambda: defaultdict(float))}
            base_rows = {k: probe.replay(c, clock, "base") for k, c in cells.items()}
            for key, rep in base_rows.items():
                s = per["base"][key[1]]
                s["cells"] += 1
                s["accuracy"] += sum(r["decision"] == "correct" for r in rep) / len(rep)
                s["ignitions"] += sum(r["ignitions"] for r in rep)
                block = 12 if key[1] == "clean_long" else 6
                seq = [r for r in rep if not r["noise"]] if any(r["noise"] for r in rep) else rep
                lat = probe.ead.correction_latencies(seq, block)
                s["corr_latency"] += sum(lat) / len(lat) if lat else 0.0
            for p in PROBES:
                changed_cells = changed_eps = ign_delta = 0
                by_stream: dict[str, int] = defaultdict(int)
                for key, cell in cells.items():
                    rep = probe.replay(cell, clock, p)
                    ref = base_rows[key]
                    n = sum(a["belief"] != b["belief"] for a, b in zip(rep, ref, strict=True))
                    changed_eps += n
                    changed_cells += bool(n)
                    by_stream[key[1]] += bool(n)
                    ign_delta += sum(r["ignitions"] for r in rep) - sum(r["ignitions"] for r in ref)
                per[p] = {
                    "cells_changed": changed_cells,
                    "episodes_changed": changed_eps,
                    "cells_changed_by_stream": dict(sorted(by_stream.items())),
                    "ignitions_delta_total": ign_delta,
                }
            per["base"] = {
                st: {
                    "accuracy": round(v["accuracy"] / v["cells"], 4),
                    "ignitions_per_cell": round(v["ignitions"] / v["cells"], 3),
                    "corr_latency": round(v["corr_latency"] / v["cells"], 3),
                }
                for st, v in sorted(per["base"].items())
            }
            out[name] = per
    finally:
        probe.ProbeSparkBrain = saved
    return out


def run_legacy() -> dict[str, Any]:
    protocol = f3.base.load_frozen_protocol()
    reference = f3.grid(_Current, protocol)
    ref_switch = f3.switch(_Current, episodes=80, steps=30, seed_start=4000)
    out: dict[str, Any] = {}
    for name, mixin in MIXINS.items():
        cls = _engine(mixin, SparkBrain, name)
        rows = f3.grid(cls, protocol)
        defect = f3.base.defect_metrics(rows, reference)
        sw = f3.switch(cls, episodes=80, steps=30, seed_start=4000)
        paired = f3.base.paired_summary(sw, ref_switch)
        out[name] = {
            "P1_padding_induced_first_ignitions": defect["P1_padding_induced_first_ignitions"],
            "P3_no_padding_onset_unchanged": defect["P3_no_padding_onset_unchanged"],
            "P3_cells": defect["P3_cells"],
            "switchworld_4000": {
                k: paired[k]
                for k in ("accuracy_all_steps", "recovery_rate", "mean_switch_latency", "ignitions")
            },
        }
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args()
    summary = {
        "status": "EXPLORATORY / NON_EVIDENTIARY",
        "probe_212": run_212(),
        "legacy": run_legacy(),
    }
    args.output.mkdir(parents=True, exist_ok=True)
    text = json.dumps(summary, indent=1, sort_keys=True)
    (args.output / "summary.json").write_text(text + "\n", encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()
