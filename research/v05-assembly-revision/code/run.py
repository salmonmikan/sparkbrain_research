"""Run the A/B/C retention streams for every Assembly-revision arm and write a bench record.

What it does (plan: ``research/v05-assembly-revision/notes/plan_cap_factorial_20261217.md``):

* 10 series x 9 arms. The first 7 arms re-run #203's evaluation on the current ``src``;
  ``recency+cap`` and ``split+cap`` are the new arms that complete the factorial under the cap.
* Each (series, arm) runs in its own process, because the revision arms swap the model
  builder in ``common`` (as #203's runner did).
* Writes ``raw_rows.jsonl.gz`` (one line per prediction row), ``summary.json`` (per-arm
  aggregate, recomputed from the raw rows), ``reference_check.json`` (comparison with #203's
  per-series summaries in ``results/reference_203/``), ``manifest.json`` and ``result.json``
  in the ``sparkbrain-result/1`` form (bench/FORMAT.md).

    python research/v05-assembly-revision/code/run.py \
        --out research/v05-assembly-revision/results/main

The full run takes about 110 CPU-minutes (about 30 minutes on 4 workers).
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import multiprocessing as mp
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

CODE = Path(__file__).resolve().parent
ROOT = CODE.parents[2]
THEME = "v05-assembly-revision"
COMMAND = "python research/v05-assembly-revision/code/run.py --out {out}"
JST = dt.timezone(dt.timedelta(hours=9))
REFERENCE = ROOT / "research" / THEME / "results" / "reference_203"

SERIES = tuple(range(10))
SPLIT_AFTER_MISSES = 2
RECENCY_DECAY = 0.8
# arm -> (split, recency, plasticity mode). Mode "base" / "cap" is the dev controller of
# streams.py; "H" is the history model with no brain.
ARMS: dict[str, tuple[bool, bool, str]] = {
    "base": (False, False, "base"),
    "cap": (False, False, "cap"),
    "H": (False, False, "H"),
    "split": (True, False, "base"),
    "recency": (False, True, "base"),
    "split+recency": (True, True, "base"),
    "split+recency+cap": (True, True, "cap"),
    # New in this theme (pre-registered 2026-12-17):
    "recency+cap": (False, True, "cap"),
    "split+cap": (True, False, "cap"),
}
REVISION_ARMS = tuple(a for a in ARMS if a not in ("base", "cap", "H"))
PHASES = ("A1", "AA_A64", "B", "A_return", "ABAB_B_return", "ABAC_C")
ROW_KEYS = ("cycle", "key", "outcome", "p1", "native", "assembly_id", "mature", "selected_class")


def slug(arm: str) -> str:
    return arm.lower().replace("+", "_")


# ---------------------------------------------------------------- one (series, arm)
def run_job(job: tuple[int, str]) -> dict[str, Any]:
    index, arm = job
    sys.path.insert(0, str(CODE))
    import common
    import streams

    from sparkbrain.v05.revision import AssemblyRevisionConfig, RevisingV05Brain

    cpu0 = time.process_time()
    split, recency, mode = ARMS[arm]
    built: list[Any] = []
    if arm in REVISION_ARMS:
        revision = AssemblyRevisionConfig(
            enable_contradiction_split=split,
            split_after_misses=SPLIT_AFTER_MISSES,
            readout_recency_decay=RECENCY_DECAY if recency else 1.0,
        )

        def build_s_model(topology: int) -> Any:
            model = common.P.Model("S")
            model.brain = RevisingV05Brain(
                common.P.V05BrainConfig(
                    topology_seed=topology,
                    enable_action=False,
                    enable_weight_learning=True,
                    enable_delay_learning=True,
                ),
                assembly_config=common.P.AssemblyConfig(max_candidates=32),
                revision_config=revision,
            )
            built.append(model)
            return model

        common.build_s_model = build_s_model
    geom = streams.geometry(index)
    result = streams.run_arm(index, geom, mode)
    rows = []
    for phase in PHASES:
        for i, row in enumerate(result["rows"][phase]):
            rows.append(
                {"series": index, "arm": arm, "phase": phase, "row": i}
                | {k: row.get(k) for k in ROW_KEYS}
            )
    splits = len(built[-1].brain.splitter.splits) if built else 0
    return {
        "series": index,
        "arm": arm,
        "geometry": geom,
        "runner_metrics": result["metrics"],
        "splits_main_line": splits,
        "rows": rows,
        "cpu_s": time.process_time() - cpu0,
    }


# ---------------------------------------------------------------- metrics from raw rows
def phase_metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Same definitions as streams.phase_metrics, recomputed from the stored raw rows."""
    half = len(rows) // 2
    correct = [r["native"] == r["outcome"] for r in rows]
    return {
        "correct": sum(correct),
        "late_correct": sum(correct[half:]),
        "abstain": sum(r["native"] is None for r in rows),
        "first_correct_pre_receipt": correct[0],
    }


def series_metrics(raw: list[dict[str, Any]]) -> dict[str, dict[str, dict[int, dict]]]:
    grouped: dict[tuple[str, int, str], list[dict[str, Any]]] = {}
    for r in raw:
        grouped.setdefault((r["arm"], r["series"], r["phase"]), []).append(r)
    out: dict[str, dict[str, dict[int, dict]]] = {}
    for (arm, series, phase), rows in grouped.items():
        rows.sort(key=lambda r: r["row"])
        out.setdefault(arm, {}).setdefault(phase, {})[series] = phase_metrics(rows)
    return out


def aggregate(table: dict[str, dict[str, dict[int, dict]]], splits: dict) -> dict[str, Any]:
    def mean(arm: str, phase: str, key: str) -> float:
        rows = table[arm][phase]
        return sum(rows[i][key] for i in SERIES) / len(SERIES)

    out: dict[str, Any] = {}
    base_first = sum(table["base"]["A_return"][i]["first_correct_pre_receipt"] for i in SERIES)
    for arm in ARMS:
        if arm not in table:
            continue
        late = [table[arm]["A_return"][i]["late_correct"] for i in SERIES]
        row = {
            "first_row_series": sum(
                table[arm]["A_return"][i]["first_correct_pre_receipt"] for i in SERIES
            ),
            "late_a_mean": sum(late) / len(late),
            "late_a_min": min(late),
            "late_a_by_series": late,
            "b_mean": mean(arm, "B", "correct"),
            "c_mean": mean(arm, "ABAC_C", "correct"),
            "b_return_mean": mean(arm, "ABAB_B_return", "correct"),
            "a1_mean": mean(arm, "A1", "correct"),
            "aa_mean": mean(arm, "AA_A64", "correct"),
            "abstain_a_return_mean": mean(arm, "A_return", "abstain"),
            "splits_total": sum(splits.get(arm, {}).values()),
        }
        c1 = row["first_row_series"] >= base_first
        c2 = row["late_a_mean"] >= 15 and row["late_a_min"] >= 12
        c3 = all(
            row[k] >= mean("base", ph, "correct") - 2
            for k, ph in (("b_mean", "B"), ("c_mean", "ABAC_C"), ("b_return_mean", "ABAB_B_return"))
        )
        partial = row["late_a_mean"] >= mean("base", "A_return", "late_correct") + 4
        row["verdict_203"] = (
            "solved" if c1 and c2 and c3 else "partial" if partial and c1 and c3 else "not_improved"
        )
        out[arm] = row
    return out


def factorial(agg: dict[str, Any]) -> dict[str, Any]:
    """Pre-registered reading: which of split / recency restores new learning under the cap."""

    def gain(arm: str) -> float:
        keys = ("b_mean", "c_mean", "b_return_mean")
        return sum(agg[arm][k] - agg["cap"][k] for k in keys) / len(keys)

    full = gain("split+recency+cap")
    share = {arm: gain(arm) / full for arm in ("recency+cap", "split+cap", "split+recency+cap")}
    r, s = share["recency+cap"], share["split+cap"]
    if r >= 0.75 and s < 0.25:
        verdict = "recency_carries"
    elif s >= 0.75 and r < 0.25:
        verdict = "split_carries"
    elif r >= 0.75 and s >= 0.75:
        verdict = "either_suffices"
    elif r < 0.75 and s < 0.75:
        verdict = "both_needed"
    else:
        verdict = "one_main_other_contributes"
    same_late = {
        arm: sum(
            a == c
            for a, c in zip(
                agg[arm]["late_a_by_series"], agg["cap"]["late_a_by_series"], strict=True
            )
        )
        for arm in ("recency+cap", "split+cap", "split+recency+cap")
    }
    return {
        "gain_over_cap": {arm: gain(arm) for arm in share},
        "share_of_full": share,
        "verdict": verdict,
        "late_a_same_series_as_cap": same_late,
    }


# ---------------------------------------------------------------- reference (#203)
def reference_check(jobs: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare per-series runner metrics with #203's stored per-series summaries."""
    keys = ("correct", "late_correct", "abstain", "first_correct_pre_receipt", "stable_from")
    checked, mismatches, missing = 0, [], []
    for job in jobs:
        arm, i = job["arm"], job["series"]
        if arm in ("base", "cap", "H"):
            path = REFERENCE / "weight_gate" / f"series-{i:02d}-summary.json"
            ref = None
            if path.exists():
                ref = json.loads(path.read_text(encoding="utf-8"))["metrics"].get(arm)
        else:
            path = REFERENCE / "revision_rerun" / f"{arm}-series-{i:02d}-summary.json"
            ref = json.loads(path.read_text(encoding="utf-8"))["metrics"] if path.exists() else None
        if ref is None:
            missing.append(f"{arm}/{i}")
            continue
        for phase in PHASES:
            for key in keys:
                checked += 1
                got, want = job["runner_metrics"][phase].get(key), ref[phase].get(key)
                if got != want:
                    mismatches.append(
                        {
                            "arm": arm,
                            "series": i,
                            "phase": phase,
                            "key": key,
                            "now": got,
                            "203": want,
                        }
                    )
    return {"checked_values": checked, "mismatches": mismatches, "not_in_203": missing}


# ---------------------------------------------------------------- record
def _commit() -> str:
    out = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True
    )
    return out.stdout.strip() or "unknown"


def metrics_for_result(agg: dict[str, Any], fac: dict[str, Any], ref: dict[str, Any]) -> dict:
    metrics: dict[str, float] = {}
    for arm, row in agg.items():
        for key in (
            "first_row_series",
            "late_a_mean",
            "late_a_min",
            "b_mean",
            "c_mean",
            "b_return_mean",
            "abstain_a_return_mean",
            "splits_total",
        ):
            metrics[f"{key}_{slug(arm)}"] = float(row[key])
    for arm, value in fac["share_of_full"].items():
        metrics[f"new_learning_share_{slug(arm)}"] = round(value, 4)
    for arm, value in fac["gain_over_cap"].items():
        metrics[f"new_learning_gain_over_cap_{slug(arm)}"] = round(value, 4)
    for arm, value in fac["late_a_same_series_as_cap"].items():
        metrics[f"late_a_same_series_as_cap_{slug(arm)}"] = float(value)
    metrics["reference_203_mismatches"] = float(len(ref["mismatches"]))
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--arms", nargs="*", default=list(ARMS))
    parser.add_argument("--series", nargs="*", type=int, default=list(SERIES))
    args = parser.parse_args()
    out: Path = args.out
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"{out} is not empty; refusing to overwrite")
    out.mkdir(parents=True, exist_ok=True)
    wall0 = time.time()
    jobs = [(i, arm) for arm in args.arms for i in args.series]
    # Slow arms first so the pool stays busy.
    jobs.sort(key=lambda j: (j[1] == "H", j[1] in ("base", "cap")))
    done: list[dict[str, Any]] = []
    ctx = mp.get_context("spawn")
    with ctx.Pool(args.workers, maxtasksperchild=1) as pool:
        for result in pool.imap_unordered(run_job, jobs):
            done.append(result)
            print(
                f"[{len(done)}/{len(jobs)}] series {result['series']} {result['arm']}"
                f" cpu {result['cpu_s']:.0f}s splits {result['splits_main_line']}",
                flush=True,
            )
    done.sort(key=lambda r: (list(ARMS).index(r["arm"]), r["series"]))
    raw = [row for job in done for row in job["rows"]]
    with gzip.open(out / "raw_rows.jsonl.gz", "wt", encoding="utf-8") as fh:
        for row in raw:
            fh.write(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n")
    jobs_meta = [{k: v for k, v in job.items() if k != "rows"} for job in done]
    (out / "jobs.json").write_text(json.dumps(jobs_meta, ensure_ascii=False) + "\n")

    table = series_metrics(raw)
    # The raw rows must reproduce the runner's own per-phase metrics.
    for job in done:
        for phase in PHASES:
            mine = table[job["arm"]][phase][job["series"]]
            theirs = job["runner_metrics"][phase]
            for key, value in mine.items():
                if theirs[key] != value:
                    raise RuntimeError(f"raw rows disagree with runner: {job['arm']} {phase} {key}")
    splits = {}
    for job in done:
        splits.setdefault(job["arm"], {})[job["series"]] = job["splits_main_line"]
    complete = all(len(table.get(arm, {}).get("A_return", {})) == len(SERIES) for arm in ARMS)
    agg = aggregate(table, splits) if complete else {}
    fac = factorial(agg) if complete else {}
    ref = reference_check(done)
    cpu = sum(job["cpu_s"] for job in done)
    summary = {
        "arms": agg,
        "factorial": fac,
        "splits_by_series": splits,
        "per_series_runner_metrics": {
            f"{job['arm']}|{job['series']}": job["runner_metrics"] for job in done
        },
        "geometry": {job["series"]: job["geometry"] for job in done if job["arm"] == "base"},
        "cpu_s": cpu,
        "wall_s": time.time() - wall0,
    }
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n")
    (out / "reference_check.json").write_text(json.dumps(ref, ensure_ascii=False, indent=1) + "\n")
    manifest = {
        "series": list(args.series),
        "arms": list(args.arms),
        "split_after_misses": SPLIT_AFTER_MISSES,
        "readout_recency_decay": RECENCY_DECAY,
        "meta_seed": 20261216,
        "commit": _commit(),
        "python": sys.version.split()[0],
        "cpu_s": cpu,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n")
    if not complete:
        print("partial run: result.json not written")
        return
    try:
        raw_ref = str((out / "raw_rows.jsonl.gz").resolve().relative_to(ROOT))
    except ValueError:
        raw_ref = str(out / "raw_rows.jsonl.gz")
    record = {
        "schema": "sparkbrain-result/1",
        "theme": THEME,
        "agent": "claude-duet",
        "command": COMMAND.format(out=out),
        "commit": manifest["commit"],
        "seeds": list(args.series),
        "config": {
            "series": "streams.geometry(index), meta seed 20261216",
            "split_after_misses": SPLIT_AFTER_MISSES,
            "readout_recency_decay": RECENCY_DECAY,
            "cap": "per-unit sum of positive input weights kept at its initial value",
            "arms": list(ARMS),
        },
        "metrics": metrics_for_result(agg, fac, ref),
        "raw": [raw_ref],
        "created": dt.datetime.now(JST).isoformat(timespec="seconds"),
    }
    (out / "result.json").write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n")
    print(json.dumps({"factorial": fac, "reference_mismatches": len(ref["mismatches"])}, indent=1))


if __name__ == "__main__":
    main()
