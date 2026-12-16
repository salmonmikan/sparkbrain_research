"""Cross-window carrier: does firing that outlasts the input carry history into decisions?

Third stage of research line C.  The continuous-time field of #213 (thinking spec v0,
``scripts/exploratory_reverberation.py``) is run as one timeline with no reset between
windows.  A cue stroke is followed after a gap by a probe stroke; the readout sees only the
probe window's per-unit spike counts, so anything it knows about the cue must have been
carried by the substrate.  The same readout, calibration and fixed legacy engine as #210
are used; the comparators are the same-capacity raw history buffer and label swap.

Pre-registration: docs/research/cross_window_carrier_preregistration_20261217.md.
EXPLORATORY / NON_EVIDENTIARY.  Scientific credit 0.  ``src`` is not modified.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import importlib.util
import json
import platform
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))


def _load(name: str) -> Any:
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


reverb = _load("exploratory_reverberation")  # #213 substrate
memory = _load("exploratory_assembly_memory")  # #210 readout, engine, summaries
prev = memory.prev

PHYSICS = {
    "edge": {"exc_gain": 3.0, "inhibition": 4.0},
    "weak": {"exc_gain": 1.0, "inhibition": 2.0},
}
LABELS = {"delayed_cue": ("forward", "backward"), "context_probe": ("action_a", "action_b")}
ARMS = (
    "F_edge_now",
    "F_weak_now",
    "R_now",
    "R_hist_lin",
    "R_hist_conj",
    "F_edge_now_swap",
    "R_hist_conj_swap",
    "none",
)
PROTOCOL: dict[str, Any] = {
    "seeds": [7101, 7102, 7103, 7104, 7105, 7106, 7107, 7108],
    "topology_seed": 41,
    "warm_ms": 3000.0,
    "cue_ms": reverb.STROKE_MS,
    "probe_resp_ms": 60.0,
    "iti_ms": 600.0,
    "gaps_ms": [30.0, 100.0, 300.0],
    "primary_gap_ms": 100.0,
    "teaching_trials": 48,
    "blocks": 4,
    "trials": 6,
    "physics": PHYSICS,
    "primary": {
        "M1": ["delayed_cue", 100.0, "F_edge_now", "F_weak_now"],
        "M2_T1": ["delayed_cue", 100.0, "F_edge_now", "R_hist_lin"],
        "M2_T2": ["context_probe", 100.0, "F_edge_now", "R_hist_conj"],
    },
    "value_criterion": "difference >= 0.05 and same sign in >= 6 of 8 seeds",
}


def xor_truth(cue: str, probe: str) -> str:
    return "action_a" if cue == probe else "action_b"


def plan(task: str, *, teaching: bool) -> list[dict[str, Any]]:
    """One trial = (cue direction, probe direction, truth, block, trial)."""
    trials = []
    if teaching:
        for i in range(PROTOCOL["teaching_trials"]):
            if task == "delayed_cue":
                cue, probe = ("forward" if i % 2 == 0 else "backward"), "backward"
            else:
                cue = "forward" if (i // 2) % 2 == 0 else "backward"
                probe = "forward" if i % 2 == 0 else "backward"
            trials.append({"cue": cue, "probe": probe, "block": 0, "trial": i})
    else:
        for block in range(PROTOCOL["blocks"]):
            for t in range(PROTOCOL["trials"]):
                if task == "delayed_cue":
                    cue, probe = ("forward" if block % 2 == 0 else "backward"), "backward"
                else:
                    block_truth = "action_a" if block % 2 == 0 else "action_b"
                    cue = "forward" if t % 2 == 0 else "backward"
                    probe = cue if block_truth == "action_a" else _other(cue)
                trials.append({"cue": cue, "probe": probe, "block": block, "trial": t})
    for trial in trials:
        trial["truth"] = (
            trial["cue"] if task == "delayed_cue" else xor_truth(trial["cue"], trial["probe"])
        )
    return trials


def _other(direction: str) -> str:
    return "backward" if direction == "forward" else "forward"


def order_code(direction: str) -> list[float]:
    return [1.0, 0.0] if direction == "forward" else [0.0, 1.0]


def simulate(physics_name: str, seed: int, task: str, gap_ms: float) -> dict[str, Any]:
    """Run teaching then evaluation on one continuous timeline; return probe-window counts."""
    physics = reverb.Physics(**PHYSICS[physics_name])
    runner = reverb.Runner(physics, noise_seed=seed, topology_seed=PROTOCOL["topology_seed"])
    runner.run(PROTOCOL["warm_ms"])
    out: dict[str, Any] = {}
    for phase in ("teaching", "evaluation"):
        counts = []
        cue_tail = []
        for trial in plan(task, teaching=phase == "teaching"):
            runner.stimulate(reverb.stroke(trial["cue"]))
            runner.run(PROTOCOL["cue_ms"])
            gap_bins = runner.run(gap_ms)
            runner.stimulate(reverb.stroke(trial["probe"]))
            probe_bins = runner.run(PROTOCOL["cue_ms"] + PROTOCOL["probe_resp_ms"])
            runner.run(PROTOCOL["iti_ms"])
            counts.append(probe_bins.sum(axis=0).astype(int).tolist())
            cue_tail.append(int(gap_bins.sum()))
        out[phase] = {"counts": counts, "gap_spikes": cue_tail}
    return out


def features(arm: str, trial: dict[str, Any], counts: dict[str, list[int]] | None) -> list[float]:
    base = arm.replace("_swap", "")
    if base == "F_edge_now":
        assert counts is not None
        return [float(x) for x in counts["edge"]]
    if base == "F_weak_now":
        assert counts is not None
        return [float(x) for x in counts["weak"]]
    if base == "R_now":
        return order_code(trial["probe"])
    if base == "R_hist_lin":
        return order_code(trial["cue"]) + order_code(trial["probe"])
    if base == "R_hist_conj":
        return memory.outer(order_code(trial["cue"]), order_code(trial["probe"]))
    raise ValueError(arm)


def engine_plan(trials: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for trial in trials:
        common = {"block": trial["block"], "trial": trial["trial"], "rule": None}
        rows.append({**common, "pos": 0, "motif": trial["cue"], "truth": None, "decision": False})
        rows.append(
            {**common, "pos": 1, "motif": trial["probe"], "truth": trial["truth"], "decision": True}
        )
    return rows


def run_cell(seed: int, task: str, gap_ms: float) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    labels = LABELS[task]
    sims = {name: simulate(name, seed, task, gap_ms) for name in PHYSICS}
    teach_trials = plan(task, teaching=True)
    eval_trials = plan(task, teaching=False)

    def counts(phase: str, i: int) -> dict[str, list[int]]:
        return {name: sims[name][phase]["counts"][i] for name in PHYSICS}

    rows: list[dict[str, Any]] = []
    info: dict[str, Any] = {
        "gap_spikes": {
            name: {ph: sims[name][ph]["gap_spikes"] for ph in sims[name]} for name in PHYSICS
        }
    }
    for arm in ARMS:
        swap = arm.endswith("_swap")
        if arm == "none":
            probs: list[float | None] = [None] * len(eval_trials)
            arm_info: dict[str, Any] = {}
        else:
            x = [features(arm, t, counts("teaching", i)) for i, t in enumerate(teach_trials)]
            y = []
            for t in teach_trials:
                truth = memory.swap_label(labels, t["truth"]) if swap else t["truth"]
                y.append(1 if truth == labels[0] else 0)
            model = memory.fit_readout(x, y)
            arm_info = {
                k: model[k]
                for k in ("teaching_accuracy", "target_confidence", "teaching_confidence")
            }
            probs = []
            for i, t in enumerate(eval_trials):
                f = features(arm, t, counts("evaluation", i))
                probs.append(prev.predict(model, f) if any(f) else None)
        readout_hits = [
            (p >= 0.5) == (t["truth"] == labels[0])
            for p, t in zip(probs, eval_trials, strict=True)
            if p is not None and abs(p - 0.5) > 1e-9
        ]
        arm_info["readout_accuracy"] = sum(readout_hits) / len(eval_trials) if eval_trials else None
        info[arm] = arm_info
        engine_probs: list[float | None] = []
        for p in probs:
            engine_probs.extend([None, p])
        cell = memory.run_engine(
            engine_probs, engine_plan(eval_trials), engine="legacy", labels=labels
        )
        for row in cell:
            row.update({"seed": seed, "task": task, "gap_ms": gap_ms, "arm": arm})
        rows.extend(cell)
    return rows, info


def _cell_job(args: tuple[int, str, float]) -> tuple[tuple[int, str, float], list, dict]:
    seed, task, gap = args
    rows, info = run_cell(seed, task, gap)
    return args, rows, info


def summarize(rows: list[dict[str, Any]], infos: dict[str, dict]) -> dict[str, Any]:
    cells: dict[tuple[str, float, str, int], list[dict[str, Any]]] = {}
    for row in rows:
        cells.setdefault((row["task"], row["gap_ms"], row["arm"], row["seed"]), []).append(row)
    per: dict[str, dict[str, Any]] = {}
    for (task, gap, arm, seed), cell in sorted(cells.items()):
        s = memory.summarize_cell(cell, flip_every=None)
        s["readout_accuracy"] = infos[f"{seed}|{task}|{gap}"][arm]["readout_accuracy"]
        s["teaching_accuracy"] = infos[f"{seed}|{task}|{gap}"][arm].get("teaching_accuracy")
        per.setdefault(f"{task}|{gap}|{arm}", {})[str(seed)] = s
    means: dict[str, dict[str, float | None]] = {}
    for key, by_seed in per.items():
        means[key] = {}
        for metric in (
            "accuracy",
            "wrong_rate",
            "withheld_rate",
            "evidence_rate",
            "readout_accuracy",
            "teaching_accuracy",
            "initial_latency",
            "mean_correction_latency",
        ):
            values = [v[metric] for v in by_seed.values() if v.get(metric) is not None]
            means[key][metric] = memory._mean([float(v) for v in values])
    primary = {}
    for name, (task, gap, a, b) in PROTOCOL["primary"].items():
        if f"{task}|{gap}|{a}" not in per or f"{task}|{gap}|{b}" not in per:
            primary[name] = {"arms": [a, b], "skipped": "primary cells not in this run"}
            continue
        diffs = [
            per[f"{task}|{gap}|{a}"][s]["accuracy"] - per[f"{task}|{gap}|{b}"][s]["accuracy"]
            for s in per[f"{task}|{gap}|{a}"]
        ]
        mean = sum(diffs) / len(diffs)
        same = sum((d > 0) if mean > 0 else (d < 0) for d in diffs)
        primary[name] = {
            "arms": [a, b],
            "mean_difference": mean,
            "per_seed": diffs,
            "same_sign_seeds": same,
            "meets_criterion": abs(mean) >= 0.05 and same >= 6,
        }
    return {"primary": primary, "means": means, "per_seed": per}


def sha_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, default=ROOT / "artifacts/exploratory/cross_window_carrier"
    )
    parser.add_argument("--seeds", type=int, nargs="*", default=PROTOCOL["seeds"])
    parser.add_argument("--gaps", type=float, nargs="*", default=PROTOCOL["gaps_ms"])
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    started = time.time()
    jobs = [(s, task, g) for s in args.seeds for task in LABELS for g in args.gaps]
    rows: list[dict[str, Any]] = []
    infos: dict[str, dict] = {}
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for (seed, task, gap), cell_rows, info in pool.map(_cell_job, jobs):
            rows.extend(cell_rows)
            infos[f"{seed}|{task}|{gap}"] = info
    args.output.mkdir(parents=True, exist_ok=True)
    raw = args.output / "raw_rows.jsonl.gz"
    with gzip.open(raw, "wt", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, sort_keys=True) + "\n")
    summary = summarize(rows, infos)
    summary["cell_info"] = infos
    (args.output / "summary.json").write_text(json.dumps(summary, indent=1, sort_keys=True))
    manifest = {
        "protocol": PROTOCOL,
        "seeds": args.seeds,
        "gaps_ms": args.gaps,
        "rows": len(rows),
        "elapsed_s": round(time.time() - started, 1),
        "python": platform.python_version(),
        "raw_rows_sha256": sha_file(raw),
        "sources": {
            p: sha_file(ROOT / p)
            for p in (
                "scripts/exploratory_cross_window_carrier.py",
                "scripts/exploratory_reverberation.py",
                "scripts/exploratory_assembly_memory.py",
                "scripts/exploratory_assembly_decision.py",
            )
        },
    }
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True))
    print(json.dumps(summary["primary"], indent=1))


if __name__ == "__main__":
    main()
