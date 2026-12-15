"""Dev exploration: gate or cap weight potentiation on mature pathways (A/B/C streams).

Plan memo: docs/research/v05_aba_weight_gate_plan_20261216.md. Not a formal run.
src/ is unchanged; arms swap in a dev subclass of the v0.5 plasticity controller.

Usage:
  python -B scripts/run_v05_aba_weight_gate_dev.py series <out_dir> <series_index>
  python -B scripts/run_v05_aba_weight_gate_dev.py summarize <out_root>
"""

from __future__ import annotations

import copy
import itertools
import json
import random
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_v05_aba_shared_prefix_wd_dev as W  # noqa: E402  (loads the pinned predecessor)

P = W.P
from sparkbrain.v05.plasticity import V05PlasticityController  # noqa: E402

ARMS = ("base", "gate", "cap", "H")
CUE_CHANNELS = "ACFHIJKLM"
LABEL = {"A": 0, "B": 1, "C": 1}
META_SEED = 20261216
TOPOLOGIES = (41, 43, 67, 89, 97)


# ---------------------------------------------------------------- inputs
def geometry(index: int) -> dict[str, Any]:
    if index == 0:
        return {"cues": {"A": "AFC", "B": "CFA", "C": "FAC"}, "offsets": [8.0, 13.0, 15.0], "topology": 41}
    rng = random.Random(f"{META_SEED}|geometry|{index}")
    channels = rng.sample(CUE_CHANNELS, 3)
    perms = ["".join(p) for p in itertools.permutations(channels)]
    rng.shuffle(perms)
    first = rng.uniform(6, 10)
    gap1, gap2 = rng.uniform(2, 6), rng.uniform(2, 6)
    return {
        "cues": {"A": perms[0], "B": perms[1], "C": perms[2]},
        "offsets": [first, first + gap1, first + gap1 + gap2],
        "topology": rng.choice(TOPOLOGIES),
    }


def occurrence(index: int, geom: dict[str, Any], key: str, cycle: int) -> dict[str, Any]:
    rng = random.Random(f"{META_SEED}|{index}|{key}|{cycle}")
    start = float(cycle * 200)
    cues = geom["cues"][key]
    others = [c for c in P.CHANNELS if c not in geom["cues"]["A"] and c != "Q"]
    rows = [P.pulse(start + rng.uniform(0, 36), rng.choice(others), 0.025) for _ in range(2)]
    for channel, offset in zip(cues, geom["offsets"], strict=True):
        rows.append(P.pulse(start + offset + rng.uniform(-0.35, 0.35), channel, 1.18))
    rows.append(P.pulse(start + 40, "Q", 1.18))
    rows.sort(key=lambda r: (r["time_ms"], r["channel"]))
    return {"occurrence_id": f"occ-{cycle:06d}", "start_ms": start, "pulses": rows, "outcome": LABEL[key], "key": key}


# ---------------------------------------------------------------- arms
class DevController(V05PlasticityController):
    __slots__ = ("mode", "pending", "initial_in", "stats")

    def apply(self, field: Any, spikes: Any) -> int:
        before = {k: e.weight for k, e in field.connections.items()}
        count = V05PlasticityController.apply(self, field, spikes)
        if self.mode == "gate":
            self.pending = {}
            for key, weight in before.items():
                edge = field.connections[key]
                if edge.weight != weight:
                    self.pending[key] = edge.weight - weight
                    edge.weight = weight
        elif self.mode == "cap":
            for target, total0 in self.initial_in.items():
                positive = [e for e in field.incoming[target] if e.weight > 0]
                total = sum(e.weight for e in positive)
                if total > total0 + 1e-12:
                    factor = total0 / total
                    for edge in positive:
                        edge.weight *= factor
                    self.stats["scaled_targets"] += 1
        return count

    def resolve(self, field: Any, keep: bool) -> None:
        if not self.pending:
            return
        if keep:
            for key, delta in self.pending.items():
                edge = field.connections[key]
                edge.weight = max(self.config.min_weight, min(self.config.max_weight, edge.weight + delta))
            self.stats["committed"] += 1
        else:
            self.stats["discarded"] += 1
        self.pending = {}


def build(arm: str, geom: dict[str, Any]) -> Any:
    if arm == "H":
        return P.Model("H")
    model = W.build_s_model(geom["topology"])
    brain = model.brain
    controller = DevController(config=brain.plasticity.config)
    controller.mode = arm
    controller.pending = {}
    controller.stats = {"committed": 0, "discarded": 0, "scaled_targets": 0}
    field = brain.base.field
    controller.initial_in = {
        unit: sum(e.weight for e in field.incoming[unit] if e.weight > 0)
        for unit in field.units
        if any(e.weight > 0 for e in field.incoming[unit])
    }
    W.ok(brain.plasticity.update_count == 0 and not brain.plasticity.eligibility, "controller swap after learning")
    brain.plasticity = controller
    return model


def run(model: Any, items: list[dict[str, Any]], sets: dict[str, list[str]] | None) -> list[dict[str, Any]]:
    rows = []
    for item in items:
        row = model.predict(P.observation(item), learn=True)
        out = {"cycle": int(item["occurrence_id"][4:]), "key": item["key"], "outcome": item["outcome"],
               "p1": row["p1"], "native": row["native"]}
        if model.brain is not None:
            brain = model.brain
            raw = row["raw_result"]
            aid = row["assembly_id"]
            out.update({
                "assembly_id": aid,
                "mature": row["mature"],
                "patterns": [p["ordered_units"] for p in raw["patterns"]],
                "units": sorted(W.firing(brain, raw, item["start_ms"])["first"], key=int),
                "first": W.firing(brain, raw, item["start_ms"])["first"],
                "readout": dict(brain.predictor.counts.get(aid, {})) if aid else {},
            })
            if sets is not None:
                out["selected_class"] = W.selection_class(aid, row["mature"], sets)
            keep = not (row["mature"] and row["native"] == item["outcome"])
            out["weight_update_kept"] = keep if brain.plasticity.pending else None
            brain.plasticity.resolve(brain.base.field, keep)
        W.ok(model.outcome(item["occurrence_id"], item["outcome"]), "receipt not unique")
        rows.append(out)
    return rows


def phase_metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    half = len(rows) // 2
    correct = [r["native"] == r["outcome"] for r in rows]
    out = {
        "n": len(rows),
        "first_native": rows[0]["native"],
        "first_p1": rows[0]["p1"],
        "first_correct_pre_receipt": correct[0],
        "correct": sum(correct),
        "wrong": sum(r["native"] is not None and r["native"] != r["outcome"] for r in rows),
        "abstain": sum(r["native"] is None for r in rows),
        "late_correct": sum(correct[half:]),
        "late_wrong": sum(r["native"] is not None and r["native"] != r["outcome"] for r in rows[half:]),
        "late_abstain": sum(r["native"] is None for r in rows[half:]),
        "first_correct": next((i for i, c in enumerate(correct) if c), None),
        "stable_from": W.stable_from(rows),
        "sequence": "".join("." if r["native"] is None else str(r["native"]) for r in rows),
    }
    if "selected_class" in rows[0]:
        cls = [r["selected_class"] for r in rows]
        out["late_class_counts"] = {c: cls[half:].count(c) for c in sorted(set(cls))}
        out["class_sequence"] = "".join({"A": "A", "B": "B", "none": ".", "immature": "i", "neither": "n", "other": "o"}[c] for c in cls)
    return out


def run_arm(index: int, geom: dict[str, Any], arm: str) -> dict[str, Any]:
    def items(key: str, cycles: range) -> list[dict[str, Any]]:
        return [occurrence(index, geom, key, c) for c in cycles]

    model = build(arm, geom)
    result: dict[str, Any] = {}
    rows_a1 = run(model, items("A", range(0, 32)), None)
    sets_a1 = W.associations(model.brain) if model.brain else None
    aa = copy.deepcopy(model)
    rows_aa = run(aa, items("A", range(32, 96)), sets_a1)
    rows_b = run(model, items("B", range(32, 64)), sets_a1)
    sets = W.associations(model.brain) if model.brain else None
    rows_a2 = run(model, items("A", range(64, 96)), sets)
    abab = copy.deepcopy(model)
    rows_b2 = run(abab, items("B", range(96, 128)), sets)
    rows_c = run(model, items("C", range(96, 128)), sets)
    phases = {"A1": rows_a1, "AA_A64": rows_aa, "B": rows_b, "A_return": rows_a2, "ABAB_B_return": rows_b2, "ABAC_C": rows_c}
    result["metrics"] = {k: phase_metrics(v) for k, v in phases.items()}
    result["rows"] = phases
    result["sets_after_A1"] = sets_a1
    result["sets_after_B"] = sets
    if model.brain is not None:
        result["controller_stats"] = {"main": model.brain.plasticity.stats, "AA": aa.brain.plasticity.stats, "ABAB": abab.brain.plasticity.stats}
        result["prototypes"] = {aid: list(c.prototype.ordered_units) for aid, c in sorted(model.brain.assemblies.candidates.items())}
        a_protos = [model.brain.assemblies.candidates[a].prototype.ordered_units for a in (sets_a1 or {}).get("A", [])]
        late = rows_aa[32:]
        result["AA_late_pattern_not_A_prototype"] = sum(
            not r["patterns"] or tuple(r["patterns"][0]) not in a_protos for r in late
        )
        result["AA_late_not_A_set"] = sum(r["selected_class"] != "A" for r in late)
    return result


def run_series(out: Path, index: int) -> None:
    W.ok(not out.exists(), "series output exists; no clobber")
    out.mkdir(parents=True)
    cpu0 = time.process_time()
    geom = geometry(index)
    arms = {}
    for arm in ARMS:
        arms[arm] = run_arm(index, geom, arm)
        W.write(out / f"arm-{arm}.json", arms[arm])
    summary = {
        "index": index,
        "geometry": geom,
        "metrics": {arm: a["metrics"] for arm, a in arms.items()},
        "sets_after_B": {arm: a["sets_after_B"] for arm, a in arms.items()},
        "controller_stats": {arm: a.get("controller_stats") for arm, a in arms.items()},
        "AA_late_not_A_set": {arm: a.get("AA_late_not_A_set") for arm, a in arms.items()},
        "AA_late_pattern_not_A_prototype": {arm: a.get("AA_late_pattern_not_A_prototype") for arm, a in arms.items()},
        "base_units_A1": sorted({u for r in arms["base"]["rows"]["A1"] for u in r["units"]}, key=int),
        "base_units_B": sorted({u for r in arms["base"]["rows"]["B"] for u in r["units"]}, key=int),
        "cpu_s": time.process_time() - cpu0,
    }
    W.write(out / "summary.json", summary)
    print(W.canonical({"index": index, "cpu_s": summary["cpu_s"]}))


def summarize(root: Path) -> None:
    series = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(root.glob("series-*/summary.json"))]
    informative = []
    for s in series:
        m, sets = s["metrics"]["base"], s["sets_after_B"]["base"]
        s["informative"] = bool(sets["A"] and sets["B"]) and m["A_return"]["late_correct"] <= 12
        if s["informative"]:
            informative.append(s)
    verdict: dict[str, Any] = {}
    for arm in ("gate", "cap"):
        if len(informative) < 3:
            verdict[arm] = "pending (<3 informative series)"
            continue
        d_p1 = [s["metrics"][arm]["A_return"]["late_correct"] - s["metrics"]["base"]["A_return"]["late_correct"] for s in informative]
        d_b = [s["metrics"][arm]["B"]["correct"] - s["metrics"]["base"]["B"]["correct"] for s in informative]
        d_c = [s["metrics"][arm]["ABAC_C"]["correct"] - s["metrics"]["base"]["ABAC_C"]["correct"] for s in informative]
        first_arm = sum(s["metrics"][arm]["A_return"]["first_correct_pre_receipt"] for s in informative)
        first_base = sum(s["metrics"]["base"]["A_return"]["first_correct_pre_receipt"] for s in informative)
        need = -(-2 * len(informative) // 3)
        a = sum(d_p1) / len(d_p1) >= 8 and sum(x >= 4 for x in d_p1) >= need
        b = sum(d_b) / len(d_b) >= -2 and sum(d_c) / len(d_c) >= -2
        c = first_arm >= first_base
        verdict[arm] = {
            "label": "compatible" if a and b and c else "retention_only" if a else "not_improved",
            "mean_delta_late_A_correct": sum(d_p1) / len(d_p1),
            "series_delta_ge4": sum(x >= 4 for x in d_p1),
            "mean_delta_B_correct": sum(d_b) / len(d_b),
            "mean_delta_C_correct": sum(d_c) / len(d_c),
            "first_A_correct_arm_vs_base": [first_arm, first_base],
        }
    drift_general = sum((s["AA_late_not_A_set"]["base"] or 0) >= 4 for s in series)
    aggregate = {
        "n_series": len(series),
        "informative": [s["index"] for s in informative],
        "verdict": verdict,
        "AA_drift_series": drift_general,
        "AA_reading": "drift_general" if 2 * drift_general > len(series) else "needs_B_attractor",
        "distinct_base_A_sequences": len({json.dumps(s["metrics"]["base"]["A_return"]["sequence"]) + json.dumps(s["base_units_A1"]) for s in series}),
        "total_cpu_s": sum(s["cpu_s"] for s in series),
        "table": [
            {"index": s["index"], "geometry": s["geometry"], "informative": s["informative"],
             **{arm: {ph: {k: s["metrics"][arm][ph][k] for k in ("correct", "late_correct", "abstain", "first_correct_pre_receipt", "stable_from")}
                      for ph in s["metrics"][arm]} for arm in ARMS},
             "AA_late_not_A_set": s["AA_late_not_A_set"], "controller_stats": s["controller_stats"]}
            for s in series
        ],
    }
    W.write(root / "aggregate.json", aggregate)
    print(W.canonical({k: aggregate[k] for k in ("informative", "verdict", "AA_drift_series", "AA_reading", "distinct_base_A_sequences", "total_cpu_s")}))


def main() -> None:
    mode, out = sys.argv[1], Path(sys.argv[2])
    if mode == "series":
        run_series(out, int(sys.argv[3]))
    elif mode == "summarize":
        summarize(out)
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
