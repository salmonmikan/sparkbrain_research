"""Is F3f ready to go into src as an opt-in? (development only, NON_EVIDENTIARY)

Pre-registration: research/ignition-stability/notes/f3f_src_readiness_prereg_20261217.md.
``src/`` is not modified. Candidates come from ``dev_ignition_f3d.py``.

- R1: SwitchWorld, fresh seeds 6000-6399 (400 episodes, 30 steps), paired with current.
- R2: the six worlds of ``sparkbrain.evaluation.runner`` (seeds 6000-6099 each, condition full).
  ``multi_object_world`` reads its predictions from ``brain.workspace``.
- R3: broadcasts and ignitions per SwitchWorld episode (report only).

    python research/ignition-stability/code/f3f_src_readiness.py --out <dir>
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import hashlib
import json
import platform
import random
import subprocess
import sys
from pathlib import Path
from statistics import mean
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))

import dev_ignition_f3d as f3d  # noqa: E402

from sparkbrain import benchmark as legacy_benchmark  # noqa: E402
from sparkbrain import worlds as legacy_worlds  # noqa: E402
from sparkbrain.engine import SparkBrain  # noqa: E402
from sparkbrain.evaluation import runner  # noqa: E402
from sparkbrain.tasks import WORLD_FACTORIES, generate_episode  # noqa: E402

SWITCH_SEEDS = range(6000, 6400)
WORLD_SEEDS = range(6000, 6100)
STEPS = 30
BOOT = 2000
SWITCH_KEYS = ("accuracy_all_steps", "recovery_rate", "mean_switch_latency")
WORLD_KEYS = ("accuracy_all_steps", "recovery_rate", "object_cross_talk", "action_accuracy")

CANDIDATES: dict[str, type] = {
    "current": f3d._Current,
    "F3b": f3d._engine(None, SparkBrain, "F3b"),
    "F3f": f3d._engine(f3d.F3fMixin, SparkBrain, "F3f"),
}
BRAINS: list[SparkBrain] = []


def _tracked(cls: type) -> type:
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        cls.__init__(self, *args, **kwargs)
        BRAINS.append(self)

    return type(f"Tracked{cls.__name__}", (cls,), {"__init__": __init__})


class _patched:
    def __init__(self, cls: type) -> None:
        self.cls = _tracked(cls)

    def __enter__(self) -> None:
        self.saved = (legacy_worlds.SparkBrain, runner.SparkBrain)
        legacy_worlds.SparkBrain = self.cls
        runner.SparkBrain = self.cls

    def __exit__(self, *exc: object) -> None:
        legacy_worlds.SparkBrain, runner.SparkBrain = self.saved


def run_switch(name: str, cls: type) -> list[dict[str, Any]]:
    rows = []
    with _patched(cls):
        for seed in SWITCH_SEEDS:
            BRAINS.clear()
            events = legacy_worlds.SwitchWorld.random_episode(seed=seed, steps=STEPS)
            m = legacy_benchmark.run_sfa_episode(events)
            brain = BRAINS[-1]
            rows.append(
                {
                    "path": "R1",
                    "candidate": name,
                    "seed": seed,
                    **{k: m[k] for k in SWITCH_KEYS},
                    "ignitions": brain.stats.ignitions,
                    "broadcasts": brain.stats.broadcasts,
                }
            )
    return rows


def run_worlds(name: str, cls: type) -> list[dict[str, Any]]:
    rows = []
    with _patched(cls):
        for world in WORLD_FACTORIES:
            for seed in WORLD_SEEDS:
                episode = generate_episode(world, seed=seed, steps=STEPS)
                res = runner.run_episode(episode, condition="full")
                rows.append(
                    {
                        "path": "R2",
                        "candidate": name,
                        "world": world,
                        "seed": seed,
                        "status": res.status,
                        **{k: res.metrics.get(k) for k in WORLD_KEYS},
                        "predictions": [r["prediction"] for r in res.steps],
                    }
                )
    return rows


def _pairs(rows: list[dict], a: str, b: str, key: str, **where: Any) -> list[float]:
    def pick(c: str) -> dict:
        return {
            (r.get("world"), r["seed"]): r[key]
            for r in rows
            if r["candidate"] == c and all(r.get(k) == v for k, v in where.items())
        }

    ra, rb = pick(a), pick(b)
    return [ra[k] - rb[k] for k in sorted(ra, key=str) if ra[k] is not None and rb[k] is not None]


def _summary(diffs: list[float]) -> dict[str, Any]:
    if not diffs:
        return {"n": 0, "mean_diff": None, "ci95": None, "changed": 0}
    rng = random.Random(0)
    n = len(diffs)
    boots = sorted(mean(rng.choices(diffs, k=n)) for _ in range(BOOT))
    return {
        "n": n,
        "mean_diff": round(mean(diffs), 6),
        "ci95": [round(boots[int(0.025 * BOOT)], 6), round(boots[int(0.975 * BOOT) - 1], 6)],
        "changed": sum(d != 0 for d in diffs),
    }


COMPARISONS = (("F3f", "current"), ("F3b", "current"), ("F3f", "F3b"))


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    r1 = [r for r in rows if r["path"] == "R1"]
    r2 = [r for r in rows if r["path"] == "R2"]
    out: dict[str, Any] = {"R1": {}, "R2": {}, "R3": {}}
    for a, b in COMPARISONS:
        out["R1"][f"{a}-{b}"] = {k: _summary(_pairs(r1, a, b, k)) for k in SWITCH_KEYS}
        out["R2"][f"{a}-{b}"] = {
            w: {k: _summary(_pairs(r2, a, b, k, world=w)) for k in WORLD_KEYS}
            for w in WORLD_FACTORIES
        }
    for c in CANDIDATES:
        mine = [r for r in r1 if r["candidate"] == c]
        out["R3"][c] = {
            "ignitions_per_episode": round(mean(r["ignitions"] for r in mine), 4),
            "broadcasts_per_episode": round(mean(r["broadcasts"] for r in mine), 4),
            "accuracy_all_steps": round(mean(r["accuracy_all_steps"] for r in mine), 6),
        }
        out["R2"].setdefault("means", {})[c] = {
            w: round(
                mean(
                    r["accuracy_all_steps"] for r in r2 if r["candidate"] == c and r["world"] == w
                ),
                6,
            )
            for w in WORLD_FACTORIES
        }
    f = out["R1"]["F3f-current"]
    a_ok = (
        f["accuracy_all_steps"]["mean_diff"] >= -0.02
        and f["recovery_rate"]["mean_diff"] >= -0.02
        and f["mean_switch_latency"]["mean_diff"] <= 0.20
    )
    w = out["R2"]["F3f-current"]
    b_ok = all(w[x]["accuracy_all_steps"]["mean_diff"] >= -0.02 for x in WORLD_FACTORIES)
    c_ok = w["multi_object_world"]["accuracy_all_steps"]["mean_diff"] >= -0.02
    out["decision"] = {"A": a_ok, "B": b_ok, "C": c_ok, "all": a_ok and b_ok and c_ok}
    return out


def decided_steps(rows: list[dict[str, Any]], world: str) -> int:
    """Steps where the primary object got a prediction, summed over all candidates.

    Added after the first full run (see notes/f3f_src_readiness_results_20261217.md): it showed
    multi_object_world at accuracy 0 for every candidate.
    """
    total = 0
    for r in rows:
        if r.get("world") != world:
            continue
        for p in r["predictions"]:
            primary = "a" if "a" in p else sorted(p)[0]
            total += p[primary] is not None
    return total


def metrics(s: dict[str, Any]) -> dict[str, float]:
    r1 = s["R1"]["F3f-current"]
    r2 = s["R2"]["F3f-current"]
    m = {
        "f3f_switchworld6000_accuracy_diff": r1["accuracy_all_steps"]["mean_diff"],
        "f3f_switchworld6000_accuracy_diff_ci_low": r1["accuracy_all_steps"]["ci95"][0],
        "f3f_switchworld6000_recovery_diff": r1["recovery_rate"]["mean_diff"],
        "f3f_switchworld6000_latency_diff": r1["mean_switch_latency"]["mean_diff"],
        "f3b_switchworld6000_accuracy_diff": s["R1"]["F3b-current"]["accuracy_all_steps"][
            "mean_diff"
        ],
        "f3f_worlds_accuracy_diff_min": min(
            r2[w]["accuracy_all_steps"]["mean_diff"] for w in WORLD_FACTORIES
        ),
        "f3f_broadcasts_ratio_vs_current": s["R3"]["F3f"]["broadcasts_per_episode"]
        / s["R3"]["current"]["broadcasts_per_episode"],
        "decision_all_pass": float(s["decision"]["all"]),
        "multi_object_world_decided_steps_all_candidates": s[
            "multi_object_world_decided_steps_all_candidates"
        ],
    }
    for w in WORLD_FACTORIES:
        m[f"f3f_{w}_accuracy_diff"] = r2[w]["accuracy_all_steps"]["mean_diff"]
    return {k: round(float(v), 6) for k, v in m.items()}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    out = args.out if args.out.is_absolute() else ROOT / args.out
    out.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    for name, cls in CANDIDATES.items():
        rows += run_switch(name, cls)
        rows += run_worlds(name, cls)
    data = b"".join(
        (json.dumps(r, sort_keys=True, separators=(",", ":")) + "\n").encode() for r in rows
    )
    with gzip.GzipFile(out / "raw_rows.jsonl.gz", "wb", mtime=0) as fh:
        fh.write(data)
    s = summarize(rows)
    s["multi_object_world_decided_steps_all_candidates"] = decided_steps(rows, "multi_object_world")
    s["status"] = "EXPLORATORY / NON_EVIDENTIARY"
    (out / "summary.json").write_text(
        json.dumps(s, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    commit = subprocess.run(
        ["git", "rev-parse", "--short=8", "HEAD"], cwd=ROOT, capture_output=True, text=True
    ).stdout.strip()
    rel = out.relative_to(ROOT).as_posix() if out.is_relative_to(ROOT) else str(out)
    result = {
        "schema": "sparkbrain-result/1",
        "theme": "ignition-stability",
        "agent": "claude-duet",
        "command": "python research/ignition-stability/code/f3f_src_readiness.py --out {out}",
        "commit": commit,
        "seeds": list(SWITCH_SEEDS),
        "config": {
            "candidates": list(CANDIDATES),
            "switchworld": {"seeds": [6000, 6399], "steps": STEPS},
            "worlds": {"names": list(WORLD_FACTORIES), "seeds": [6000, 6099], "steps": STEPS},
            "bootstrap": {"resamples": BOOT, "rng_seed": 0},
            "raw_sha256_uncompressed": hashlib.sha256(data).hexdigest(),
            "python": platform.python_version(),
            "platform": platform.platform(),
        },
        "metrics": metrics(s),
        "raw": [f"{rel}/raw_rows.jsonl.gz"],
        "created": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
    }
    (out / "result.json").write_text(
        json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    print(json.dumps(s["decision"], indent=1))
    print(json.dumps(result["metrics"], indent=1))


if __name__ == "__main__":
    main()
