"""Dev exploration: A->B->A return with weight x delay learning 2x2 from one shared prefix.

Starts from the PR #173 frozen design (shared A32/B32 prefix, four suffix branches that
change only the weight/delay learning flags). Plan memo:
docs/research/v05_aba_shared_prefix_wd_plan_20261215.md. Not a formal run.

Usage:
  python -B scripts/run_v05_aba_shared_prefix_wd_dev.py series <out_dir> <seed> <topology>
  python -B scripts/run_v05_aba_shared_prefix_wd_dev.py baseline <out_dir> <seed>
  python -B scripts/run_v05_aba_shared_prefix_wd_dev.py summarize <out_dir>
"""

from __future__ import annotations

import copy
import hashlib
import json
import statistics
import subprocess
import sys
import time
import types
from dataclasses import replace
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

PRED_COMMIT = "61e743dbee4376300345405ae9e292c59efdf5a1"
PRED_PATH = "scripts/temporal_reuse_loop_probe.py"
PRED_SHA256 = "28ea3207cc5b9a2cce2219df7754a22cd8f05c83915eb4962630450dc0e220ae"
BRANCHES = {"W+D+": (True, True), "W-D+": (False, True), "W+D-": (True, False), "W-D-": (False, False)}
PROBE_ROWS = (0, 8, 16, 24, 32)
TRANSPLANT_ROWS = (16, 32)
LATE = range(16, 32)
SHIFT_MS = 0.25


def ok(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def write(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(canonical(value) + "\n", encoding="utf-8")


def load_predecessor() -> Any:
    source = subprocess.run(
        ["git", "show", f"{PRED_COMMIT}:{PRED_PATH}"], cwd=ROOT, capture_output=True, check=True
    ).stdout
    ok(hashlib.sha256(source).hexdigest() == PRED_SHA256, "predecessor bytes differ")
    try:
        import resource  # noqa: F401
    except ImportError:  # Windows: the predecessor imports it but our path never calls it.
        sys.modules["resource"] = types.ModuleType("resource")
    module = types.ModuleType("frozen_temporal_reuse_predecessor")
    module.__file__ = str(ROOT / PRED_PATH)
    sys.modules[module.__name__] = module
    exec(compile(source, str(ROOT / PRED_PATH), "exec"), module.__dict__)
    return module


P = load_predecessor()
from sparkbrain.v04.contracts import SignalPulse  # noqa: E402
from sparkbrain.v05.assemblies import pattern_similarity  # noqa: E402


# ---------------------------------------------------------------- model helpers
def build_s_model(topology: int) -> Any:
    model = P.Model("S")
    if topology != 41:
        model.brain = P.IntegratedV05Brain(
            P.V05BrainConfig(
                topology_seed=topology,
                enable_action=False,
                enable_weight_learning=True,
                enable_delay_learning=True,
            ),
            assembly_config=P.AssemblyConfig(max_candidates=32),
        )
    ok(model.brain.config.topology_seed == topology, "topology not applied")
    return model


def edges(brain: Any) -> dict[tuple[int, int], tuple[float, float]]:
    return {k: (e.weight, e.delay_ms) for k, e in brain.base.field.connections.items()}


def wiring_delta(before: dict, after: dict) -> dict[str, Any]:
    dw = [abs(after[k][0] - v[0]) for k, v in before.items()]
    dd = [abs(after[k][1] - v[1]) for k, v in before.items()]
    return {
        "max_abs_dw": max(dw),
        "sum_abs_dw": sum(dw),
        "edges_dw": sum(x > 0 for x in dw),
        "max_abs_dd": max(dd),
        "sum_abs_dd": sum(dd),
        "edges_dd": sum(x > 0 for x in dd),
    }


def flagless(state: dict[str, Any]) -> dict[str, Any]:
    state = copy.deepcopy(state)
    for path in (("config",), ("plasticity", "config")):
        cursor = state
        for key in path:
            cursor = cursor[key]
        cursor["enable_weight_learning"] = "FLAG"
        cursor["enable_delay_learning"] = "FLAG"
    return state


def set_flags(brain: Any, weight: bool, delay: bool) -> None:
    before = flagless(brain.state_dict())
    brain.config = replace(brain.config, enable_weight_learning=weight, enable_delay_learning=delay)
    brain.plasticity.config = replace(
        brain.plasticity.config, enable_weight_learning=weight, enable_delay_learning=delay
    )
    ok(flagless(brain.state_dict()) == before, "flag intervention changed other state")


def associations(brain: Any) -> dict[str, list[str]]:
    sets: dict[str, list[str]] = {"A": [], "B": [], "neither": []}
    mature = brain.assemblies.config.mature_episodes
    for aid, cand in sorted(brain.assemblies.candidates.items()):
        table = brain.predictor.counts.get(aid, {})
        n0, n1 = table.get("0", 0), table.get("1", 0)
        if cand.episode_count >= mature and n0 > n1:
            sets["A"].append(aid)
        elif cand.episode_count >= mature and n1 > n0:
            sets["B"].append(aid)
        else:
            sets["neither"].append(aid)
    return sets


def firing(brain: Any, raw: dict[str, Any], start_ms: float) -> dict[str, Any]:
    receptors = set(brain.base.field.receptor_ids)
    first: dict[int, float] = {}
    count: dict[int, int] = {}
    for row in raw["v04_result"]["spikes"]:
        uid = row["unit_id"]
        if uid in receptors:
            continue
        first.setdefault(uid, row["time_ms"] - start_ms)
        count[uid] = count.get(uid, 0) + 1
    return {"first": {str(k): v for k, v in sorted(first.items())}, "count": {str(k): v for k, v in sorted(count.items())}}


def compare_firing(ref: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    a, b = set(ref["first"]), set(new["first"])
    common = sorted(a & b)
    shifts = [new["first"][u] - ref["first"][u] for u in common]
    return {
        "presence_changed": len(a ^ b),
        "gained": sorted(b - a, key=int),
        "lost": sorted(a - b, key=int),
        "common": len(common),
        "first_shift_ge_025": sum(abs(s) >= SHIFT_MS for s in shifts),
        "median_abs_shift": statistics.median([abs(s) for s in shifts]) if shifts else None,
        "count_changed": sum(ref["count"][u] != new["count"][u] for u in common),
        "jaccard": len(a & b) / max(1, len(a | b)),
    }


def selection_class(aid: str | None, mature: bool, frozen: dict[str, list[str]]) -> str:
    if aid is None:
        return "none"
    if not mature:
        return "immature"
    for key in ("A", "B"):
        if aid in frozen[key]:
            return key
    return "other" if aid not in frozen["neither"] else "neither"


def proto_scores(brain: Any, patterns: list[Any], fixed: dict[str, list[Any]]) -> dict[str, Any]:
    out = {}
    for key, protos in fixed.items():
        out[key] = max(
            (pattern_similarity(proto, pat) for proto in protos for pat in patterns), default=None
        )
    return out


def cue_pulses(cue: int, start: float) -> list[dict[str, Any]]:
    rows = [
        P.pulse(start + offset, channel, 1.18)
        for channel, offset in zip(("AFC", "CFA")[cue], (8, 13, 15), strict=True)
    ]
    rows.append(P.pulse(start + 40, "Q", 1.18))
    return sorted(rows, key=lambda r: (r["time_ms"], r["channel"]))


def probe(brain: Any, cue: int, start: float, frozen: dict, fixed: dict) -> dict[str, Any]:
    brain = copy.deepcopy(brain)
    pulses = [SignalPulse(**row) for row in cue_pulses(cue, start)]
    result = brain.process_episode(
        pulses,
        episode_id=f"probe-{cue}-{start}",
        learn_assembly=False,
        learn_field=False,
        explore_action=False,
    )
    raw = result.as_dict()
    act = brain.pending_activation
    table = brain.predictor.counts.get(act.assembly_id, {}) if act else {}
    return {
        "cue": cue,
        "start_ms": start,
        "firing": firing(brain, raw, start),
        "patterns": [p["ordered_units"] for p in raw["patterns"]],
        "selected": act.assembly_id if act else None,
        "selected_class": selection_class(act.assembly_id if act else None, bool(act and act.mature), frozen),
        "readout": dict(table),
        "native": None if result.prediction.value is None else int(result.prediction.value),
        "proto_scores": proto_scores(brain, list(result.patterns), fixed),
    }


def transplant(fork_brain: Any, branch_brain: Any) -> Any:
    """Fork-start state (history, homeostasis, receptors) with the branch's wiring only."""
    brain = copy.deepcopy(fork_brain)
    learned = edges(branch_brain)
    for key, edge in brain.base.field.connections.items():
        edge.weight, edge.delay_ms = learned[key]
    for rows in brain.base.field.outgoing.values():
        rows.sort(key=lambda e: (e.delay_ms, e.target_id))
    ok(edges(brain) == learned, "transplant failed")
    return brain


def run_row(model: Any, supplied: dict[str, Any], frozen: dict | None, fixed: dict | None) -> dict[str, Any]:
    row = model.predict(P.observation(supplied), learn=True)
    out = {
        "occurrence_id": supplied["occurrence_id"],
        "outcome": supplied["outcome"],
        "p1": row["p1"],
        "native": row["native"],
    }
    if model.brain is not None:
        brain = model.brain
        raw = row["raw_result"]
        step = brain.results[-1]
        aid = row["assembly_id"]
        out.update(
            {
                "assembly_id": aid,
                "mature": row["mature"],
                "readout": dict(brain.predictor.counts.get(aid, {})) if aid else {},
                "activations": [
                    [a["assembly_id"], round(a["similarity"], 6), a["mature"]]
                    for a in raw["assembly_activations"]
                ],
                "patterns": [p["ordered_units"] for p in raw["patterns"]],
                "firing": firing(brain, raw, supplied["start_ms"]),
                "changed_weights": row["changed_weights"],
                "changed_delays": row["changed_delays"],
                "first_projection": P.digest(
                    {
                        "emitted": raw["emitted_pulses"],
                        "spikes": raw["v04_result"]["spikes"],
                        "patterns": raw["patterns"],
                        "activations": raw["assembly_activations"],
                        "prediction": raw["prediction"],
                    }
                ),
            }
        )
        if frozen is not None:
            out["selected_class"] = selection_class(aid, row["mature"], frozen)
            out["proto_scores"] = proto_scores(brain, list(step.patterns), fixed)
    ok(model.outcome(supplied["occurrence_id"], supplied["outcome"]), "receipt not unique")
    return out


# ---------------------------------------------------------------- metrics
def stable_from(rows: list[dict[str, Any]]) -> int | None:
    if not rows or rows[-1]["native"] != rows[-1]["outcome"]:
        return None
    i = len(rows)
    while i > 0 and rows[i - 1]["native"] == rows[i - 1]["outcome"]:
        i -= 1
    return i


def metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(rows)
    wrong = [r["native"] is not None and r["native"] != r["outcome"] for r in rows]
    abstain = [r["native"] is None for r in rows]
    correct = [r["native"] == r["outcome"] for r in rows]
    out = {
        "first_p1": rows[0]["p1"],
        "first_native": rows[0]["native"],
        "first4_correct": sum(correct[:4]),
        "first4_brier": sum((r["p1"] - r["outcome"]) ** 2 for r in rows[:4]) / 4,
        "late_wrong": sum(wrong[i] for i in LATE),
        "late_abstain": sum(abstain[i] for i in LATE),
        "late_correct": sum(correct[i] for i in LATE),
        "wrong": sum(wrong),
        "abstain": sum(abstain),
        "correct": sum(correct),
        "first_correct": next((i for i, c in enumerate(correct) if c), None),
        "first_wrong": next((i for i, w in enumerate(wrong) if w), None),
        "stable_from": stable_from(rows),
        "last8_correct": sum(correct[-8:]),
        "brier": sum((r["p1"] - r["outcome"]) ** 2 for r in rows) / n,
        "native_sequence": "".join("." if r["native"] is None else str(r["native"]) for r in rows),
    }
    if "selected_class" in rows[0]:
        cls = [r["selected_class"] for r in rows]
        out["late_B_selected"] = sum(cls[i] == "B" for i in LATE)
        out["B_selected"] = sum(c == "B" for c in cls)
        out["first_B_selected"] = next((i for i, c in enumerate(cls) if c == "B"), None)
        out["class_sequence"] = "".join({"A": "A", "B": "B", "none": ".", "immature": "i", "neither": "n", "other": "o"}[c] for c in cls)
        out["multi_pattern_rows"] = sum(len(r["patterns"]) > 1 for r in rows)
    return out


# ---------------------------------------------------------------- stages
def run_series(out: Path, seed: int, topology: int) -> None:
    ok(not out.exists(), "series output exists; no clobber")
    out.mkdir(parents=True)
    cpu0, wall0 = time.process_time(), time.perf_counter()
    prefix = [P.occurrence(seed, "prefix", i) for i in range(64)]
    suffix = [P.occurrence(seed, "return", i) for i in range(32)]
    model = build_s_model(topology)
    prefix_rows = [run_row(model, item, None, None) for item in prefix]
    eligibility = P.eligibility(model.brain, suffix[0]["start_ms"])
    frozen = associations(model.brain)
    fixed = {
        key: [model.brain.assemblies.candidates[a].prototype for a in frozen[key]] for key in ("A", "B")
    }
    fork_brain = copy.deepcopy(model.brain)
    fork_edges = edges(fork_brain)
    write(out / "prefix.json", {"rows": prefix_rows, "eligibility": eligibility, "associations": frozen,
                                "prototypes": {k: [p.as_dict() for p in v] for k, v in fixed.items()},
                                "prefix_metrics_A": metrics(prefix_rows[:32]), "prefix_metrics_B": metrics(prefix_rows[32:])})
    branches: dict[str, Any] = {}
    for name, (w, d) in BRANCHES.items():
        branch = copy.deepcopy(model)
        set_flags(branch.brain, w, d)
        rows, probes, wiring = [], {}, {}
        for k in range(33):
            if k in PROBE_ROWS:
                start = suffix[k]["start_ms"] if k < 32 else suffix[-1]["start_ms"] + 200
                probes[k] = {"A": probe(branch.brain, 0, start, frozen, fixed), "B": probe(branch.brain, 1, start, frozen, fixed)}
                wiring[k] = wiring_delta(fork_edges, edges(branch.brain))
                if k in TRANSPLANT_ROWS:
                    moved = transplant(fork_brain, branch.brain)
                    probes[k]["A_wiring_only"] = probe(moved, 0, start, frozen, fixed)
                    probes[k]["B_wiring_only"] = probe(moved, 1, start, frozen, fixed)
            if k < 32:
                rows.append(run_row(branch, suffix[k], frozen, fixed))
        branches[name] = {"rows": rows, "probes": probes, "wiring": wiring, "metrics": metrics(rows)}
    first = {name: b["rows"][0]["first_projection"] for name, b in branches.items()}
    ok(len(set(first.values())) == 1, f"first suffix invariant violated: {first}")
    probe0 = {name: canonical(b["probes"][0]) for name, b in branches.items()}
    ok(len(set(probe0.values())) == 1, "fork-start probes differ across branches")
    ref = branches["W-D-"]
    for name, b in branches.items():
        base_a = b["probes"][0]["A"]["firing"]
        b["stage"] = {
            str(k): {
                "wiring": b["wiring"][k],
                "probeA_vs_fork": compare_firing(base_a, b["probes"][k]["A"]["firing"]),
                "probeA_vs_WmDm": compare_firing(ref["probes"][k]["A"]["firing"], b["probes"][k]["A"]["firing"]),
                "probeA_class": b["probes"][k]["A"]["selected_class"],
                "probeA_patterns": b["probes"][k]["A"]["patterns"],
                "probeA_proto_scores": b["probes"][k]["A"]["proto_scores"],
                "probeB_class": b["probes"][k]["B"]["selected_class"],
                **(
                    {
                        "wiring_only_probeA_vs_fork": compare_firing(base_a, b["probes"][k]["A_wiring_only"]["firing"]),
                        "wiring_only_probeA_class": b["probes"][k]["A_wiring_only"]["selected_class"],
                        "wiring_only_probeA_patterns": b["probes"][k]["A_wiring_only"]["patterns"],
                        "wiring_only_probeB_class": b["probes"][k]["B_wiring_only"]["selected_class"],
                    }
                    if k in TRANSPLANT_ROWS
                    else {}
                ),
            }
            for k in PROBE_ROWS
        }
        b["trajectory_vs_WmDm"] = [
            compare_firing(ref["rows"][i]["firing"], b["rows"][i]["firing"])["presence_changed"] for i in range(32)
        ]
    for name, b in branches.items():
        write(out / f"branch-{name}.json", b)
    summary = {
        "seed": seed,
        "topology": topology,
        "associations": frozen,
        "eligibility": eligibility["eligible"],
        "metrics": {name: b["metrics"] for name, b in branches.items()},
        "stage": {name: b["stage"] for name, b in branches.items()},
        "trajectory_presence_vs_WmDm": {name: b["trajectory_vs_WmDm"] for name, b in branches.items()},
        "first_row_invariant": True,
        "cpu_s": time.process_time() - cpu0,
        "wall_s": time.perf_counter() - wall0,
    }
    write(out / "summary.json", summary)
    print(canonical({k: summary[k] for k in ("seed", "topology", "cpu_s")}))


def run_baseline(out: Path, seed: int) -> None:
    ok(not out.exists(), "baseline output exists; no clobber")
    out.mkdir(parents=True)
    cpu0 = time.process_time()
    stream = [P.occurrence(seed, "prefix", i) for i in range(64)] + [P.occurrence(seed, "return", i) for i in range(32)]
    result = {}
    for arm in ("H", "R"):
        model = P.Model(arm)
        rows = [run_row(model, item, None, None) for item in stream]
        result[arm] = {"rows": rows, "metrics": metrics(rows[64:]), "slots": len(model.memory) if arm == "H" else len(model.prototypes)}
    result["cpu_s"] = time.process_time() - cpu0
    write(out / "baseline.json", result)
    print(canonical({"seed": seed, "cpu_s": result["cpu_s"]}))


def contrasts(values: dict[str, float]) -> dict[str, float]:
    pp, mp, pm, mm = (values[b] for b in BRANCHES)
    return {"W_at_D+": pp - mp, "W_at_D-": pm - mm, "D_at_W+": pp - pm, "D_at_W-": mp - mm, "interaction": pp - mp - pm + mm}


def summarize(root: Path) -> None:
    series = []
    for path in sorted(root.glob("series-*/summary.json")):
        s = json.loads(path.read_text(encoding="utf-8"))
        primary = {b: s["metrics"][b]["late_B_selected"] for b in BRANCHES}
        s["primary"] = primary
        s["contrasts"] = contrasts(primary)
        s["identifiable"] = bool(s["associations"]["A"] and s["associations"]["B"]) and primary["W+D+"] >= 4
        series.append(s)
    target = [s for s in series if s["identifiable"]]
    verdict = "no_identifiable_series"
    if target:
        need = -(-2 * len(target) // 3)
        w_main = sum(s["contrasts"]["W_at_D+"] >= 4 and s["contrasts"]["W_at_D-"] >= 4 for s in target)
        d_main = sum(s["contrasts"]["D_at_W+"] >= 4 and s["contrasts"]["D_at_W-"] >= 4 for s in target)
        history = sum(s["primary"]["W-D-"] >= 4 for s in target)
        if 2 * history >= len(target):
            verdict = "state_history_main (W-D- also crosses)"
        elif w_main >= need and d_main < need:
            verdict = "weight_main"
        elif d_main >= need and w_main < need:
            verdict = "delay_main"
        elif w_main >= need and d_main >= need:
            verdict = "both"
        else:
            verdict = "mixed_or_undetermined"
        decision = {"n_target": len(target), "need": need, "w_main": w_main, "d_main": d_main, "history": history}
    else:
        decision = {"n_target": 0}
    baselines = {}
    for path in sorted(root.glob("baseline-*/baseline.json")):
        b = json.loads(path.read_text(encoding="utf-8"))
        baselines[path.parent.name] = {arm: b[arm]["metrics"] for arm in ("H", "R")} | {"cpu_s": b["cpu_s"]}
    cpu = sum(s["cpu_s"] for s in series) + sum(b["cpu_s"] for b in baselines.values())
    write(
        root / "aggregate.json",
        {
            "series": [
                {k: s[k] for k in ("seed", "topology", "associations", "primary", "contrasts", "identifiable", "metrics", "cpu_s")}
                for s in series
            ],
            "verdict": verdict,
            "decision": decision,
            "baselines": baselines,
            "total_cpu_s": cpu,
        },
    )
    print(canonical({"verdict": verdict, "decision": decision, "total_cpu_s": cpu}))


def main() -> None:
    mode, out = sys.argv[1], Path(sys.argv[2])
    if mode == "series":
        run_series(out, int(sys.argv[3]), int(sys.argv[4]))
    elif mode == "baseline":
        run_baseline(out, int(sys.argv[3]))
    elif mode == "summarize":
        summarize(out)
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
