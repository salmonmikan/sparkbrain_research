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

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
import dev_ignition_stability_f3 as f3  # noqa: E402
import dev_sense_to_ignition_clock_probe as probe  # noqa: E402

PROBES = ("pure1", "pure3", "reeval1", "reeval3")
RAW: list[dict[str, Any]] = []  # per-cell / per-episode results, written next to the summary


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
    """Re-ignition needs an evidence ID never recorded before (repeats do not count)."""

    def _process_event(self, event):  # type: ignore[no-untyped-def]
        self._f3f_fresh = False
        super()._process_event(event)

    def _record_evidence(self, spark, event):  # type: ignore[no-untyped-def]
        if event.evidence_id and event.metadata.get("origin_kind") == "external":
            seen = self.__dict__.setdefault("_f3f_seen", set())
            self._f3f_fresh = event.evidence_id not in seen
            seen.add(event.evidence_id)
        super()._record_evidence(spark, event)

    def _maybe_ignite(self, now, coalitions):  # type: ignore[no-untyped-def]
        if coalitions and coalitions[0].hypothesis_id == self._last_ignition_hypothesis:
            if not getattr(self, "_f3f_fresh", False):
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
                    RAW.append(
                        {
                            "path": "212",
                            "candidate": name,
                            "arm": key[0],
                            "stream": key[1],
                            "seed": key[2],
                            "probe": p,
                            "beliefs": [r["belief"] for r in rep],
                            "base_beliefs": [r["belief"] for r in ref],
                            "ignitions": [r["ignitions"] for r in rep],
                            "base_ignitions": [r["ignitions"] for r in ref],
                        }
                    )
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


RAW_210 = ROOT / "artifacts/exploratory/assembly_memory/raw_rows.jsonl.gz"


def replay_210(cell: list[dict[str, Any]], labels: tuple[str, str], clock: str, kind: str):
    ead = probe.ead
    saved = ead.HYPOTHESES
    ead.HYPOTHESES = labels
    try:
        brain = probe.build_engine(clock)
    finally:
        ead.HYPOTHESES = saved
    dt = ead.PROTOCOL["engine"]["episode_dt"]
    out = []
    for i, row in enumerate(cell):
        t = i * dt
        events = None
        if row["decision_point"] and row["p_a"] is not None:
            events = ead.evidence_events(row["p_a"])
        for (_, strength), label in zip(events or [], labels, strict=False):
            probe._evidence(brain, t, i, label, strength, f"obs:{i}:{label}")
        if kind != "base":
            for k in range(int(kind[-1])):
                brain.schedule(
                    time=t,
                    kind=EventKind.STIMULUS,
                    source="pure" if kind.startswith("pure") else "probe",
                    target=f"hypothesis:{labels[k % 2]}",
                    strength=0.0,
                    priority=1,
                    metadata={"origin_kind": "internal"},
                )
        before = len(brain.ignitions)
        brain.run()
        out.append({"belief": brain.belief_label, "ignitions": len(brain.ignitions) - before})
    return out


def run_210() -> dict[str, Any]:
    sys.path.insert(0, str(ROOT / "scripts"))
    import exploratory_assembly_memory as mem

    cells: dict[tuple, list[dict[str, Any]]] = defaultdict(list)
    with gzip.open(RAW_210, "rt", encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            if r["engine"] == "legacy":
                cells[(r["task"], r["stream"], r["arm"], r["seed"])].append(r)
    for v in cells.values():
        v.sort(key=lambda r: r["episode"])
    saved = probe.ProbeSparkBrain
    out: dict[str, Any] = {"cells": len(cells)}
    mismatch = 0
    try:
        for name, mixin in {"current": None, **MIXINS}.items():
            if name == "current":
                probe.ProbeSparkBrain, clock = saved, "evaluation"
            else:
                probe.ProbeSparkBrain = _engine(mixin, saved, f"{name}Probe210")
                clock = STABILITY_CLOCK_EVIDENCE_COMPETITION
            base = {
                k: replay_210(c, tuple(mem.LABELS[k[0]]), clock, "base") for k, c in cells.items()
            }
            if name == "current":
                mismatch = sum(
                    a["belief"] != b["belief"]
                    for k, c in cells.items()
                    for a, b in zip(base[k], c, strict=True)
                )
            res = {}
            for p in PROBES:
                changed = eps = ign = 0
                for k, c in cells.items():
                    rep = replay_210(c, tuple(mem.LABELS[k[0]]), clock, p)
                    n = sum(a["belief"] != b["belief"] for a, b in zip(rep, base[k], strict=True))
                    RAW.append(
                        {
                            "path": "210",
                            "candidate": name,
                            "task": k[0],
                            "stream": k[1],
                            "arm": k[2],
                            "seed": k[3],
                            "probe": p,
                            "beliefs": [r["belief"] for r in rep],
                            "base_beliefs": [r["belief"] for r in base[k]],
                            "ignitions": [r["ignitions"] for r in rep],
                            "base_ignitions": [r["ignitions"] for r in base[k]],
                        }
                    )
                    changed += bool(n)
                    eps += n
                    ign += sum(r["ignitions"] for r in rep) - sum(r["ignitions"] for r in base[k])
                res[p] = {"cells_changed": changed, "episodes_changed": eps, "ignitions_delta": ign}
            out[name] = res
    finally:
        probe.ProbeSparkBrain = saved
    out["sanity_default_belief_mismatches_vs_saved"] = mismatch
    return out


def run_legacy() -> dict[str, Any]:
    protocol = f3.base.load_frozen_protocol()
    reference = f3.grid(_Current, protocol)
    ref_switch = f3.switch(_Current, episodes=80, steps=30, seed_start=4000)
    for row in ref_switch:
        RAW.append(
            {"path": "switchworld", "candidate": "current", "seed": 4000 + row["episode"], **row}
        )
    for row in reference:
        RAW.append({"path": "grid166", "candidate": "current", **row})
    out: dict[str, Any] = {}
    for name, mixin in MIXINS.items():
        cls = _engine(mixin, SparkBrain, name)
        rows = f3.grid(cls, protocol)
        defect = f3.base.defect_metrics(rows, reference)
        sw = f3.switch(cls, episodes=80, steps=30, seed_start=4000)
        RAW.extend(
            {"path": "switchworld", "candidate": name, "seed": 4000 + r["episode"], **r} for r in sw
        )
        RAW.extend({"path": "grid166", "candidate": name, **r} for r in rows)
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


def _write_raw(output: Path, name: str) -> None:
    import hashlib
    import platform
    import subprocess

    data = b"".join(
        (json.dumps(r, sort_keys=True, separators=(",", ":")) + "\n").encode() for r in RAW
    )
    with gzip.GzipFile(output / f"{name}.jsonl.gz", "wb", mtime=0) as fh:
        fh.write(data)
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True
    ).stdout.strip()
    manifest = {
        "raw_rows": f"{name}.jsonl.gz",
        "rows": len(RAW),
        "raw_sha256_uncompressed": hashlib.sha256(data).hexdigest(),
        "git_commit_at_run": commit,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "candidates": ["current", *MIXINS],
        "probes": list(PROBES),
        "switchworld": {"seeds": [4000, 4079], "steps": 30},
        "replay_inputs": [
            probe.RAW.relative_to(ROOT).as_posix(),
            RAW_210.relative_to(ROOT).as_posix(),
        ],
    }
    (output / f"{name}_manifest.json").write_text(
        json.dumps(manifest, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--path-210", action="store_true")
    args = ap.parse_args()
    if args.path_210:
        result = run_210()
        args.output.mkdir(parents=True, exist_ok=True)
        text = json.dumps(result, indent=1, sort_keys=True)
        path = args.output / "probe_210.json"
        path.write_text(text + "\n", encoding="utf-8", newline="\n")
        _write_raw(args.output, "raw_210")
        print(text)
        return
    summary = {
        "status": "EXPLORATORY / NON_EVIDENTIARY",
        "probe_212": run_212(),
        "legacy": run_legacy(),
    }
    args.output.mkdir(parents=True, exist_ok=True)
    text = json.dumps(summary, indent=1, sort_keys=True)
    (args.output / "summary.json").write_text(text + "\n", encoding="utf-8", newline="\n")
    _write_raw(args.output, "raw_rows")
    print(text)


if __name__ == "__main__":
    main()
