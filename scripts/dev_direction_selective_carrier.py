"""Direction-selective recurrent coupling: can the cue's content survive 100 ms? (dev)

Line C stage 4 (minimal).  #218 found the cue readable 30 ms after the stroke but lost by
100 ms in the #213 edge-band field.  Here the excitatory edges that carry a stroke in one
direction more than in the other (the target fires one conduction delay after the source,
more often for forward than for backward, or the reverse) are strengthened, so activity that
keeps going should keep going along a direction-specific chain.  Control: the same number of
random excitatory edges strengthened by the same factor.  ``src`` is not modified; weights
are changed on the field instance built by ``exploratory_reverberation``.

Pre-registration: docs/research/direction_selective_carrier_dev_20261217.md.
EXPLORATORY / NON_EVIDENTIARY.  Scientific credit 0.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import platform
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import exploratory_cross_window_carrier as cwc  # noqa: E402

reverb, memory, prev = cwc.reverb, cwc.memory, cwc.prev

PROTOCOL = {
    "seeds": [7201, 7202, 7203, 7204, 7205, 7206, 7207, 7208],
    "base_physics": {"exc_gain": 3.0, "inhibition": 4.0},
    "imprint": {"strokes_per_direction": 10, "window_ms": 3.0, "edges_per_direction": 60},
    "boost": 1.6,
    "gap_ms": 100.0,
    "conditions": ["baseline", "selective", "random"],
    "segments": ["cue", "gap_0_30", "gap_30_100", "probe"],
    "primary": ["gap_30_100", "selective", "random"],
    "value_criterion": "difference >= 0.05 and same sign in >= 6 of 8 seeds",
}


def imprint_edges() -> dict[str, list[tuple[int, int]]]:
    """Edges whose source->target firing (at the conduction delay) depends on direction.

    Calibrated once on a noise-free default field (gain 1, inhibition 2), topology 41.
    """
    cfg = PROTOCOL["imprint"]
    physics = reverb.Physics(exc_gain=1.0, inhibition=2.0, noise_rate_hz=0.0)
    runner = reverb.Runner(physics, noise_seed=0)
    runner.run(300.0)
    edges = [(k, e) for k, e in sorted(runner.field.connections.items()) if e.weight > 0]
    counts = {}
    for direction in ("forward", "backward"):
        runner.spike_log.clear()
        for _ in range(cfg["strokes_per_direction"]):
            runner.stimulate(reverb.stroke(direction))
            runner.run(reverb.STROKE_MS + 30.0)
            runner.run(400.0)
        by_unit: dict[int, list[float]] = {}
        for t, u in runner.spike_log:
            by_unit.setdefault(u, []).append(t)
        c = np.zeros(len(edges))
        for i, (_key, e) in enumerate(edges):
            src = np.array(by_unit.get(e.source_id, []))
            tgt = np.array(by_unit.get(e.target_id, []))
            if not len(src) or not len(tgt):
                continue
            lag = tgt[None, :] - src[:, None]
            c[i] = np.sum((lag >= e.delay_ms) & (lag <= e.delay_ms + cfg["window_ms"]))
        counts[direction] = c
    delta = counts["forward"] - counts["backward"]
    order = np.argsort(delta, kind="stable")
    k = cfg["edges_per_direction"]
    fwd = [edges[i][0] for i in order[::-1][:k] if delta[i] > 0]
    bwd = [edges[i][0] for i in order[:k] if delta[i] < 0]
    return {"forward": fwd, "backward": bwd}


def boosted_runner(condition: str, seed: int, chosen: dict) -> reverb.Runner:
    runner = reverb.Runner(reverb.Physics(**PROTOCOL["base_physics"]), noise_seed=seed)
    if condition == "baseline":
        return runner
    if condition in ("selective", "selective_loop"):
        keys = [tuple(k) for k in list(chosen["forward"]) + list(chosen["backward"])]
        if condition == "selective_loop":
            reverse = [(b, a) for a, b in keys]
            keys += [
                k
                for k in reverse
                if k in runner.field.connections
                and runner.field.connections[k].weight > 0
                and k not in keys
            ]
    elif condition == "random_loop":
        n = loop_edge_count(runner, chosen)
        positive = sorted(k for k, e in runner.field.connections.items() if e.weight > 0)
        rng = np.random.default_rng(seed + 900)
        keys = [positive[i] for i in rng.choice(len(positive), size=n, replace=False)]
    else:
        positive = sorted(k for k, e in runner.field.connections.items() if e.weight > 0)
        rng = np.random.default_rng(seed + 900)
        n = len(chosen["forward"]) + len(chosen["backward"])
        keys = [positive[i] for i in rng.choice(len(positive), size=n, replace=False)]
    for key in keys:
        runner.field.connections[tuple(key)].weight *= PROTOCOL["boost"]
    return runner


def loop_edge_count(runner: reverb.Runner, chosen: dict) -> int:
    keys = [tuple(k) for k in list(chosen["forward"]) + list(chosen["backward"])]
    extra = {
        (b, a)
        for a, b in keys
        if (b, a) in runner.field.connections
        and runner.field.connections[(b, a)].weight > 0
        and (b, a) not in keys
    }
    return len(keys) + len(extra)


def simulate(condition: str, seed: int, chosen: dict) -> dict:
    runner = boosted_runner(condition, seed, chosen)
    runner.run(cwc.PROTOCOL["warm_ms"])
    gap = PROTOCOL["gap_ms"]
    out = {}
    for phase in ("teaching", "evaluation"):
        rows = []
        for trial in cwc.plan("delayed_cue", teaching=phase == "teaching"):
            runner.stimulate(reverb.stroke(trial["cue"]))
            cue = runner.run(cwc.PROTOCOL["cue_ms"])
            g1 = runner.run(30.0)
            g2 = runner.run(gap - 30.0)
            runner.stimulate(reverb.stroke(trial["probe"]))
            probe = runner.run(cwc.PROTOCOL["cue_ms"] + cwc.PROTOCOL["probe_resp_ms"])
            runner.run(cwc.PROTOCOL["iti_ms"])
            rows.append(
                {
                    "cue": cue.sum(axis=0).tolist(),
                    "gap_0_30": g1.sum(axis=0).tolist(),
                    "gap_30_100": g2.sum(axis=0).tolist(),
                    "probe": probe.sum(axis=0).tolist(),
                }
            )
        out[phase] = rows
    return out


def heldout(sim: dict, segment: str, *, swap: bool = False) -> tuple[float | None, list]:
    """Held-out accuracy of the cue from one segment, and calibrated p per evaluation trial."""
    teach = cwc.plan("delayed_cue", teaching=True)
    evals = cwc.plan("delayed_cue", teaching=False)
    x = [r[segment] for r in sim["teaching"]]
    y = [(1 if t["truth"] == "forward" else 0) ^ int(swap) for t in teach]
    if not any(any(v) for v in x):
        return None, [None] * len(evals)
    model = memory.fit_readout(x, y)
    probs = [prev.predict(model, r[segment]) for r in sim["evaluation"]]
    hits = [
        (prev._logit(model, r[segment]) > 0) == (t["truth"] == "forward")
        for r, t in zip(sim["evaluation"], evals, strict=True)
    ]
    return sum(hits) / len(hits), probs


def engine_accuracy(probs: list) -> float:
    evals = cwc.plan("delayed_cue", teaching=False)
    engine_probs: list = []
    for p in probs:
        engine_probs.extend([None, p])
    rows = memory.run_engine(
        engine_probs, cwc.engine_plan(evals), engine="legacy", labels=("forward", "backward")
    )
    return memory.summarize_cell(rows, flip_every=None)["accuracy"]


def job(args: tuple) -> tuple[tuple, dict]:
    condition, seed, chosen = args
    sim = simulate(condition, seed, chosen)
    res: dict = {}
    for seg in PROTOCOL["segments"]:
        acc, _ = heldout(sim, seg)
        spikes = sum(sum(r[seg]) for r in sim["evaluation"]) / len(sim["evaluation"])
        res[seg] = {"heldout_accuracy": acc, "spikes_per_trial": spikes}
    _, probs = heldout(sim, "probe")
    _, probs_swap = heldout(sim, "probe", swap=True)
    res["engine_probe_now"] = engine_accuracy(probs)
    res["engine_probe_now_swap"] = engine_accuracy(probs_swap)
    raw = []
    for phase in ("teaching", "evaluation"):
        trials = cwc.plan("delayed_cue", teaching=phase == "teaching")
        for i, (trial, obs) in enumerate(zip(trials, sim[phase], strict=True)):
            row = {
                "condition": condition,
                "seed": seed,
                "phase": phase,
                "index": i,
                **{k: trial[k] for k in ("cue", "probe", "truth", "block", "trial")},
                "counts": obs,
            }
            if phase == "evaluation":
                row["p_forward_probe"] = probs[i]
                row["p_forward_probe_swap"] = probs_swap[i]
            raw.append(row)
    res["_raw"] = raw
    return (condition, seed), res


def compare(results: dict, seeds: list[int], seg: str, a: str, b: str) -> dict:
    diffs = [
        (results[f"{a}|{s}"][seg]["heldout_accuracy"] or 0.5)
        - (results[f"{b}|{s}"][seg]["heldout_accuracy"] or 0.5)
        for s in seeds
    ]
    mean = sum(diffs) / len(diffs)
    same = sum((d > 0) if mean > 0 else (d < 0) for d in diffs)
    return {
        "segment": seg,
        "arms": [a, b],
        "mean_difference": mean,
        "per_seed": diffs,
        "same_sign_seeds": same,
        "meets_criterion": abs(mean) >= 0.05 and same >= 6,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, nargs="*", default=PROTOCOL["seeds"])
    parser.add_argument(
        "--loop",
        action="store_true",
        help="follow-up: also boost the reverse edges (closed loops) vs equal-count random",
    )
    parser.add_argument(
        "--output", type=Path, default=ROOT / "artifacts/exploratory/direction_selective_carrier"
    )
    args = parser.parse_args()
    if args.loop:
        PROTOCOL["conditions"] = ["selective_loop", "random_loop"]
        PROTOCOL["primary"] = ["gap_30_100", "selective_loop", "random_loop"]
        args.output = args.output.parent / (args.output.name + "_loop")
    chosen = imprint_edges()
    jobs = [(c, s, chosen) for c in PROTOCOL["conditions"] for s in args.seeds]
    results = {}
    with ProcessPoolExecutor(max_workers=14) as pool:
        raw_rows = []
        for (c, s), r in pool.map(job, jobs):
            raw_rows.extend(r.pop("_raw"))
            results[f"{c}|{s}"] = r
    # same-capacity raw history buffer (cue + probe order code), through the same engine
    evals = cwc.plan("delayed_cue", teaching=False)
    teach = cwc.plan("delayed_cue", teaching=True)
    raw_model = memory.fit_readout(
        [cwc.features("R_hist_lin", t, None) for t in teach],
        [1 if t["truth"] == "forward" else 0 for t in teach],
    )
    raw_engine = engine_accuracy(
        [prev.predict(raw_model, cwc.features("R_hist_lin", t, None)) for t in evals]
    )
    means = {}
    for c in PROTOCOL["conditions"]:
        cells = [results[f"{c}|{s}"] for s in args.seeds]
        m: dict = {}
        for seg in PROTOCOL["segments"]:
            accs = [
                x[seg]["heldout_accuracy"] for x in cells if x[seg]["heldout_accuracy"] is not None
            ]
            m[seg] = {
                "heldout_accuracy": sum(accs) / max(1, len(accs)),
                "spikes_per_trial": sum(x[seg]["spikes_per_trial"] for x in cells) / len(cells),
            }
        m["engine_probe_now"] = sum(x["engine_probe_now"] for x in cells) / len(cells)
        m["engine_probe_now_swap"] = sum(x["engine_probe_now_swap"] for x in cells) / len(cells)
        means[c] = m
    seg, a, b = PROTOCOL["primary"]
    out = {
        "protocol": PROTOCOL,
        "imprinted_edges": {k: [list(e) for e in v] for k, v in chosen.items()},
        "primary": compare(results, args.seeds, seg, a, b),
        "secondary_vs_baseline": compare(results, args.seeds, seg, a, "baseline")
        if "baseline" in PROTOCOL["conditions"]
        else None,
        "means": means,
        "raw_hist_lin_engine_accuracy": raw_engine,
        "per_seed": results,
    }
    args.output.mkdir(parents=True, exist_ok=True)
    raw_bytes = b"".join(
        (json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n").encode() for row in raw_rows
    )
    with open(args.output / "raw_rows.jsonl.gz", "wb") as fh:
        with gzip.GzipFile(fileobj=fh, mode="wb", mtime=0) as gz:
            gz.write(raw_bytes)
    summary_text = json.dumps(out, indent=1, sort_keys=True)
    (args.output / "summary.json").write_text(summary_text)
    manifest = {
        "protocol": PROTOCOL,
        "seeds_run": args.seeds,
        "rows": len(raw_rows),
        "raw_rows_sha256": hashlib.sha256(raw_bytes).hexdigest(),
        "summary_sha256": hashlib.sha256(summary_text.encode()).hexdigest(),
        "source_sha256": {
            name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
            for name in (
                "scripts/dev_direction_selective_carrier.py",
                "scripts/exploratory_cross_window_carrier.py",
                "scripts/exploratory_reverberation.py",
                "scripts/exploratory_assembly_memory.py",
                "scripts/exploratory_assembly_decision.py",
            )
        },
        "python": sys.version,
        "platform": platform.platform(),
    }
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True))
    print(
        json.dumps(
            {
                "primary": out["primary"],
                "vs_baseline": out["secondary_vs_baseline"],
                "means": means,
                "raw_hist_lin_engine": raw_engine,
            },
            indent=1,
        )
    )


if __name__ == "__main__":
    main()
