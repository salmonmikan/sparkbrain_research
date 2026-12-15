"""Post-hoc dev arm: confirmed-prediction prototype tracking (see weight gate plan addendum).

Usage: python -B scripts/run_v05_aba_prototype_track_posthoc_dev.py <out_dir> <series_index>
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_v05_aba_weight_gate_dev as G  # noqa: E402

W, P = G.W, G.P
_orig_predict = P.Model.predict


def tracked_outcome_hook(model, item, row) -> None:
    brain = model.brain
    act = brain.pending_activation
    if act is None or not row["mature"] or row["native"] != item["outcome"]:
        return
    step = brain.results[-1]
    pattern = next((p for p in step.patterns if p.pattern_id == act.pattern_id), None)
    if pattern is not None:
        brain.assemblies.candidates[act.assembly_id].prototype = pattern
        brain.plasticity.stats["tracked"] = brain.plasticity.stats.get("tracked", 0) + 1


def run_with_hook(model, items, sets, hook=None):
    rows = []
    for item in items:
        row = model.predict(P.observation(item), learn=True)
        out = {"cycle": int(item["occurrence_id"][4:]), "key": item["key"], "outcome": item["outcome"],
               "p1": row["p1"], "native": row["native"]}
        brain = model.brain
        raw = row["raw_result"]
        aid = row["assembly_id"]
        first = W.firing(brain, raw, item["start_ms"])["first"]
        out.update({"assembly_id": aid, "mature": row["mature"],
                    "patterns": [p["ordered_units"] for p in raw["patterns"]],
                    "units": sorted(first, key=int), "first": first,
                    "readout": dict(brain.predictor.counts.get(aid, {})) if aid else {}})
        if sets is not None:
            out["selected_class"] = W.selection_class(aid, row["mature"], sets)
        if hook is not None:
            hook(model, item, row)
        W.ok(model.outcome(item["occurrence_id"], item["outcome"]), "receipt not unique")
        rows.append(out)
    return rows


def main() -> None:
    out, index = Path(sys.argv[1]), int(sys.argv[2])
    W.ok(not out.exists(), "output exists; no clobber")
    out.mkdir(parents=True)
    cpu0 = time.process_time()
    G.run = lambda model, items, sets: run_with_hook(model, items, sets, tracked_outcome_hook)
    geom = G.geometry(index)
    arm = G.run_arm(index, geom, "base")  # default plasticity; DevController mode "base" is a no-op
    W.write(out / "arm-track.json", arm)
    W.write(out / "summary.json", {"index": index, "geometry": geom, "metrics": arm["metrics"],
                                   "sets_after_B": arm["sets_after_B"], "stats": arm.get("controller_stats"),
                                   "AA_late_not_A_set": arm.get("AA_late_not_A_set"),
                                   "cpu_s": time.process_time() - cpu0})
    print(W.canonical({"index": index, "cpu_s": time.process_time() - cpu0}))


if __name__ == "__main__":
    main()
