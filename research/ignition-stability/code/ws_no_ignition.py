"""Why does multi_object_world never ignite? (seeds 6000-6099, all three clocks)

For every Coalition evaluation, records which ignition conditions the top Coalition fails, in
three versions of the same episodes:

- ``as_is``: the evaluator's world (one sensor name per object)
- ``one_source_enough``: engine config ``min_support_sources=1``
- ``sensor_per_evidence``: only the sensor name changes, to one per object and kind of evidence

    python research/ignition-stability/code/ws_no_ignition.py --out <dir>
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from dataclasses import replace
from pathlib import Path
from statistics import mean
from typing import Any

from ws_compare import CLOCKS, ROOT, write_result

from sparkbrain.engine import SparkBrain
from sparkbrain.evaluation import runner
from sparkbrain.tasks import generate_episode

SEEDS = range(6000, 6100)
VERSIONS = ("as_is", "one_source_enough", "sensor_per_evidence")


def run(version: str, clock: str, seed: int) -> dict[str, Any]:
    fails: Counter[str] = Counter()
    brains: list[SparkBrain] = []
    top_diversity = [0]

    class Probe(SparkBrain):
        def __init__(self, config: Any = None) -> None:
            if version == "one_source_enough":
                config = replace(config, min_support_sources=1)
            super().__init__(config, stability_clock=CLOCKS[clock])
            brains.append(self)

        def _maybe_ignite(self, now: float, coalitions: list) -> None:
            top, c = coalitions[0], self.config
            second = coalitions[1].score if len(coalitions) > 1 else 0.0
            top_diversity[0] = max(top_diversity[0], top.diversity)
            fails["evaluations"] += 1
            missed = {
                "sources": top.diversity < c.min_support_sources,
                "score": top.score < c.ignition_threshold,
                "margin": top.score - second < c.ignition_margin,
                "stability": top.stability < c.stability_evaluations,
            }
            fails.update(k for k, v in missed.items() if v)
            fails["only_sources"] += missed["sources"] and sum(missed.values()) == 1
            super()._maybe_ignite(now, coalitions)

        def inject_stimulus(self, **kw: Any) -> None:
            if version == "sensor_per_evidence":
                kw["metadata"] = {
                    **kw["metadata"],
                    "sensor": f"{kw['metadata']['sensor']}:{kw['label']}",
                }
            super().inject_stimulus(**kw)

    original = runner.SparkBrain
    runner.SparkBrain = Probe
    try:
        res = runner.run_episode(generate_episode("multi_object_world", seed=seed, steps=30))
    finally:
        runner.SparkBrain = original
    return {
        "version": version,
        "clock": clock,
        "seed": seed,
        "ignitions": brains[-1].stats.ignitions,
        "accuracy_all_steps": res.metrics["accuracy_all_steps"],
        "top_diversity_max": top_diversity[0],
        **{f"fails_{k}" if k != "evaluations" else k: v for k, v in sorted(fails.items())},
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    out = args.out if args.out.is_absolute() else ROOT / args.out
    rows = [run(v, c, s) for v in VERSIONS for c in CLOCKS for s in SEEDS]
    s: dict[str, Any] = {}
    for v in VERSIONS:
        for c in CLOCKS:
            mine = [r for r in rows if r["version"] == v and r["clock"] == c]
            total = {
                k: sum(r.get(k, 0) for r in mine)
                for k in (
                    "evaluations",
                    "ignitions",
                    "fails_sources",
                    "fails_score",
                    "fails_margin",
                    "fails_stability",
                    "fails_only_sources",
                )
            }
            s.setdefault(v, {})[c] = {
                **total,
                "top_diversity_max": max(r["top_diversity_max"] for r in mine),
                "accuracy_all_steps": round(mean(r["accuracy_all_steps"] for r in mine), 6),
            }
    m = {
        "multi_object_as_is_top_diversity_max": max(
            x["top_diversity_max"] for x in s["as_is"].values()
        ),
        "multi_object_as_is_sources_fail_fraction": min(
            x["fails_sources"] / x["evaluations"] for x in s["as_is"].values()
        ),
        "multi_object_split_sensor_ignitions_per_episode_current": s["sensor_per_evidence"][
            "current"
        ]["ignitions"]
        / len(SEEDS),
    }
    m = {k: round(float(v), 6) for k, v in m.items()}
    write_result(
        out,
        "python research/ignition-stability/code/ws_no_ignition.py --out {out}",
        rows,
        s,
        m,
        list(SEEDS),
        {"versions": VERSIONS, "clocks": CLOCKS},
    )
    print(json.dumps(s, indent=1))
    print(json.dumps(m, indent=1))


if __name__ == "__main__":
    main()
