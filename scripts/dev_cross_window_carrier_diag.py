"""Post-hoc diagnostic for the cross-window carrier run (dev, not pre-registered).

Where is the cue lost?  On the same continuous timeline as the main run (delayed_cue),
fit the same readout on teaching trials and score held-out evaluation trials using the
per-unit spike counts of (a) the cue window, (b) the first 30 ms after the cue stroke,
(c) the rest of the gap, (d) the probe window.  EXPLORATORY / NON_EVIDENTIARY.
"""

from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import exploratory_cross_window_carrier as cwc  # noqa: E402

reverb, memory, prev = cwc.reverb, cwc.memory, cwc.prev
SEGMENTS = ("cue", "gap_first30", "gap_rest", "probe")


def simulate(physics_name: str, seed: int, gap_ms: float, probe_current: float = 1.2) -> dict:
    physics = reverb.Physics(**cwc.PHYSICS[physics_name])
    runner = reverb.Runner(physics, noise_seed=seed, topology_seed=cwc.PROTOCOL["topology_seed"])
    runner.run(cwc.PROTOCOL["warm_ms"])
    out = {}
    for phase in ("teaching", "evaluation"):
        rows = []
        for trial in cwc.plan("delayed_cue", teaching=phase == "teaching"):
            runner.stimulate(reverb.stroke(trial["cue"]))
            cue = runner.run(cwc.PROTOCOL["cue_ms"])
            g1 = runner.run(30.0)
            g2 = runner.run(gap_ms - 30.0)
            runner.stimulate(reverb.stroke(trial["probe"], current=probe_current))
            probe = runner.run(cwc.PROTOCOL["cue_ms"] + cwc.PROTOCOL["probe_resp_ms"])
            runner.run(cwc.PROTOCOL["iti_ms"])
            rows.append(
                {
                    "cue": cue.sum(axis=0).tolist(),
                    "gap_first30": g1.sum(axis=0).tolist(),
                    "gap_rest": g2.sum(axis=0).tolist(),
                    "probe": probe.sum(axis=0).tolist(),
                }
            )
        out[phase] = rows
    return out


def score(sim: dict, segment: str) -> dict:
    teach = cwc.plan("delayed_cue", teaching=True)
    evals = cwc.plan("delayed_cue", teaching=False)
    x = [r[segment] for r in sim["teaching"]]
    y = [1 if t["truth"] == "forward" else 0 for t in teach]
    if not any(any(v) for v in x):
        return {"teaching_accuracy": None, "heldout_accuracy": None, "spikes_per_trial": 0.0}
    model = prev.fit_logistic(x, y)
    tacc = sum((prev._logit(model, f) > 0) == bool(t) for f, t in zip(x, y, strict=True)) / len(y)
    hits = [
        (prev._logit(model, r[segment]) > 0) == (t["truth"] == "forward")
        for r, t in zip(sim["evaluation"], evals, strict=True)
    ]
    spikes = sum(sum(r[segment]) for r in sim["evaluation"]) / len(evals)
    return {
        "teaching_accuracy": tacc,
        "heldout_accuracy": sum(hits) / len(hits),
        "spikes_per_trial": spikes,
    }


def job(args: tuple) -> tuple[tuple, dict]:
    physics, seed, gap = args[:3]
    probe_current = args[3] if len(args) > 3 else 1.2
    sim = simulate(physics, seed, gap, probe_current)
    return args, {seg: score(sim, seg) for seg in SEGMENTS}


def probe_scan() -> None:
    """Dev scan: probe strength x gap, probe-window held-out accuracy only."""
    currents = (0.3, 0.6, 1.2)
    gaps = (30.0, 100.0)
    jobs = [
        (p, s, g, c)
        for p in ("edge", "weak")
        for s in cwc.PROTOCOL["seeds"]
        for g in gaps
        for c in currents
    ]
    results = {}
    with ProcessPoolExecutor(max_workers=14) as pool:
        for (p, s, g, c), r in pool.map(job, jobs):
            results[f"{p}|{s}|{g}|{c}"] = r
    means = {}
    for p in ("edge", "weak"):
        for g in gaps:
            for c in currents:
                cells = [results[f"{p}|{s}|{g}|{c}"]["probe"] for s in cwc.PROTOCOL["seeds"]]
                acc = [x["heldout_accuracy"] for x in cells if x["heldout_accuracy"] is not None]
                spikes = [x["spikes_per_trial"] for x in cells]
                means[f"{p}|gap{g}|probe{c}"] = {
                    "probe_heldout_accuracy": sum(acc) / max(1, len(acc)),
                    "seeds_with_spikes": len(acc),
                    "probe_spikes_per_trial": sum(spikes) / len(spikes),
                }
    out = ROOT / "artifacts/exploratory/cross_window_carrier/probe_scan_dev.json"
    out.write_text(json.dumps({"means": means, "per_seed": results}, indent=1, sort_keys=True))
    print(json.dumps(means, indent=1))


def main() -> None:
    jobs = [(p, s, g) for p in ("edge", "weak") for s in cwc.PROTOCOL["seeds"] for g in (100.0,)]
    results = {}
    with ProcessPoolExecutor(max_workers=14) as pool:
        for (p, s, g), r in pool.map(job, jobs):
            results[f"{p}|{s}|{g}"] = r
    means = {}
    for p in ("edge", "weak"):
        for seg in SEGMENTS:
            cells = [results[f"{p}|{s}|100.0"][seg] for s in cwc.PROTOCOL["seeds"]]
            means[f"{p}|{seg}"] = {
                k: sum(c[k] for c in cells if c[k] is not None)
                / max(1, sum(c[k] is not None for c in cells))
                for k in ("teaching_accuracy", "heldout_accuracy", "spikes_per_trial")
            }
    out = ROOT / "artifacts/exploratory/cross_window_carrier/diagnostic_posthoc.json"
    out.write_text(json.dumps({"means": means, "per_seed": results}, indent=1, sort_keys=True))
    print(json.dumps(means, indent=1))


if __name__ == "__main__":
    if "--probe-scan" in sys.argv:
        probe_scan()
    else:
        main()
