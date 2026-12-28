"""workspace_report: does reading the workspace get worse with F3f? (engine part)

Plan and decision rule: research/ignition-stability/notes/workspace_task_plan_20261228.md.
The task itself is in ``ws_task.py``. ``src/`` is not modified; the clocks are the ones in
``sparkbrain.engine`` (current = "evaluation", F3b = "evidence_competition", F3f =
"evidence_gated").

    python research/ignition-stability/code/ws_compare.py --out <dir>

About four minutes on four CPUs.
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
from collections import defaultdict
from collections.abc import Iterable
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import mean
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))

import ws_task as t  # noqa: E402

from sparkbrain.engine import SparkBrain  # noqa: E402
from sparkbrain.evaluation import runner  # noqa: E402
from sparkbrain.model import BrainConfig, Spark, SparkKind  # noqa: E402
from sparkbrain.worlds import EVIDENCE_BY_STATE, EVIDENCE_WEIGHTS  # noqa: E402

CLOCKS = {
    "current": "evaluation",
    "F3b": "evidence_competition",
    "F3f": "evidence_gated",
}
MAIN_SEEDS = range(100_000, 104_000)
TILT_SEEDS = range(200_000, 201_000)
VARIANT_SEEDS = range(300_000, 300_500)
MARGIN = -0.02
BOOT = 2000
SHUFFLES = 5
CELLS = [(k, lay) for k in t.KINDS for lay in t.LAYOUTS]

# name -> (world, engine config overrides). One thing changed at a time; report only.
VARIANTS: dict[str, tuple[t.World, dict[str, Any]]] = {
    "noise_low": (t.World(noise=0.05), {}),
    "noise_high": (t.World(noise=0.30), {}),
    "change_none": (t.World(change=0.0), {}),
    "change_high": (t.World(change=0.8), {}),
    "pace_fast": (t.World(pace=0.5), {}),
    "pace_slow": (t.World(pace=2.0), {}),
    "slots_3": (t.BASE, {"workspace_slots": 3}),
    "slots_8": (t.BASE, {"workspace_slots": 8}),
}


def build_brain(clock: str, overrides: dict[str, Any] | None = None) -> SparkBrain:
    """The evaluator's multi-object brain with the given clock, plus one unconnected sensor."""

    class Clocked(SparkBrain):
        def __init__(self, config: BrainConfig | None = None) -> None:
            super().__init__(config, stability_clock=CLOCKS[clock])

    original = runner.SparkBrain
    runner.SparkBrain = Clocked
    try:
        brain = runner._build_multi_object_brain(BrainConfig(**(overrides or {})), t.OBJECTS)
    finally:
        runner.SparkBrain = original
    brain.add_spark(
        Spark(
            id="sensory:tick",
            label="tick",
            kind=SparkKind.SENSORY,
            organ="perception:other",
            threshold=0.55,
            base_threshold=0.55,
            decay_tau=0.45,
            metadata={"post_fire_residual": 0.05},
        )
    )
    return brain


def run_question(q: t.Question, clock: str, overrides: dict[str, Any] | None = None) -> SparkBrain:
    brain = build_brain(clock, overrides)
    for o in q.observations:
        name = f"{o.obj}:{o.evidence}" if o.obj else o.evidence
        # One sensor per object and kind of evidence, as in the evaluator's other worlds. With one
        # sensor per object (multi_object_world) no Coalition ever gets a second support source.
        brain.inject_stimulus(
            target=f"sensory:{name}",
            label=o.evidence,
            time=max(brain.time, o.time),
            source=f"sensor:{name}",
            evidence_id=o.evidence_id,
            metadata={"sensor": f"sensor:{name}"},
        )
        brain.run()
    return brain


def workspace_items(brain: SparkBrain) -> list[t.Item]:
    return [t.Item(*w.hypothesis_id.split(":")[1:], w.ignition_time) for w in brain.workspace]


def question(kind: str, layout: str, seed: int, condition: str) -> t.Question:
    world = VARIANTS[condition][0] if condition in VARIANTS else t.BASE
    q = t.make_question(
        kind,
        layout,
        seed,
        EVIDENCE_BY_STATE,
        tuple(EVIDENCE_WEIGHTS),
        world=world,
        resend=condition == "resend",
    )
    return t.add_unrelated(q) if condition == "unrelated" else q


def run_job(job: tuple[str, str, str, list[int], tuple[str, ...]]) -> list[dict[str, Any]]:
    condition, kind, layout, seeds, clocks = job
    overrides = VARIANTS[condition][1] if condition in VARIANTS else {}
    rows = []
    for seed in seeds:
        q = question(kind, layout, seed, condition)
        for clock in clocks:
            brain = run_question(q, clock, overrides)
            items = workspace_items(brain)
            answer = t.read_workspace(q, items)
            rows.append(
                {
                    "condition": condition,
                    "kind": kind,
                    "layout": layout,
                    "seed": seed,
                    "clock": clock,
                    "truth": q.answer,
                    "answer": answer,
                    "score": round(t.score(q, answer), 6),
                    "items": [[i.obj, i.label, round(i.time, 4)] for i in items],
                    "ignitions": brain.stats.ignitions,
                    "broadcasts": brain.stats.broadcasts,
                }
            )
    return rows


def jobs() -> list[tuple[str, str, str, list[int], tuple[str, ...]]]:
    def split(seeds: range, size: int = 250) -> Iterable[list[int]]:
        return (list(seeds[i : i + size]) for i in range(0, len(seeds), size))

    pair = ("current", "F3f")
    out = [("main", k, lay, s, tuple(CLOCKS)) for k, lay in CELLS for s in split(MAIN_SEEDS)]
    out += [("unrelated", k, lay, s, pair) for k, lay in CELLS for s in split(TILT_SEEDS)]
    out += [("resend", "live", lay, s, pair) for lay in t.LAYOUTS for s in split(TILT_SEEDS)]
    out += [
        (v, k, lay, s, pair) for v in VARIANTS for k, lay in CELLS for s in split(VARIANT_SEEDS)
    ]
    return out


# --- Counting (from the rows only, so stored rows can be counted again) ------------------------


def controls(rows: list[dict[str, Any]], kind: str, layout: str, clock: str) -> dict[str, float]:
    """Readers that lack the content; all should sit at chance."""
    mine = [
        r
        for r in rows
        if (r["condition"], r["kind"], r["layout"], r["clock"]) == ("main", kind, layout, clock)
    ]
    qs = [question(kind, layout, r["seed"], "main") for r in mine]
    items = [[t.Item(*i) for i in r["items"]] for r in mine]
    rng = random.Random(f"shuffle:{kind}:{layout}")
    shuffled = []
    for _ in range(SHUFFLES):
        order = list(range(len(qs)))
        rng.shuffle(order)
        # Pair each question with the workspace of the next episode in a random cycle; times are
        # kept relative to the question.
        for here, there in zip(order, order[1:] + order[:1], strict=True):
            shift = qs[here].query_time - qs[there].query_time
            moved = [t.Item(i.obj, i.label, i.time + shift) for i in items[there]]
            shuffled.append(t.score(qs[here], t.read_workspace(qs[here], moved)))
    others = [t.score(q, t.read_others(q, it)) for q, it in zip(qs, items, strict=True)]
    last = [t.score(q, t.read_last_observation(q, EVIDENCE_WEIGHTS)) for q in qs]
    log = [t.score(q, t.read_log(q, EVIDENCE_BY_STATE, len(EVIDENCE_WEIGHTS))) for q in qs]
    return {
        "chance": round(t.CHANCE[kind], 6),
        "shuffled": round(mean(shuffled), 6),
        "others": round(mean(others), 6),
        "last_observation": round(mean(last), 6),
        "log_reference": round(mean(log), 6),
    }


def control_distances(blocks: dict[str, Any]) -> list[float]:
    """Distance from chance. ``others`` counts for what / same only: when other objects were last
    seen says something about whether the asked one is still live, so it is reported, not judged."""
    return [
        abs(c[name] - c["chance"])
        for cell, by_clock in blocks.items()
        for c in by_clock.values()
        for name in (("shuffled",) if cell.startswith("live") else ("shuffled", "others"))
    ]


def summary_of(diffs: list[float]) -> dict[str, Any]:
    rng = random.Random(0)
    n = len(diffs)
    # The differences take few values, so resample counts instead of every element.
    counts: dict[float, int] = defaultdict(int)
    for d in diffs:
        counts[round(d, 6)] += 1
    values = sorted(counts)
    weights = [counts[v] for v in values]
    boots = sorted(mean(rng.choices(values, weights=weights, k=n)) for _ in range(BOOT))
    return {
        "n": n,
        "mean_diff": round(mean(diffs), 6),
        "ci95": [round(boots[int(0.025 * BOOT)], 6), round(boots[int(0.975 * BOOT) - 1], 6)],
        "better": sum(d > 0 for d in diffs),
        "worse": sum(d < 0 for d in diffs),
    }


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    cell: dict[tuple, dict[int, dict[str, Any]]] = defaultdict(dict)
    for r in rows:
        cell[(r["condition"], r["kind"], r["layout"], r["clock"])][r["seed"]] = r

    def diffs(condition: str, kind: str, layout: str, a: str, b: str) -> list[float]:
        ra, rb = cell[(condition, kind, layout, a)], cell[(condition, kind, layout, b)]
        return [ra[s]["score"] - rb[s]["score"] for s in sorted(ra)]

    levels: dict[str, Any] = {}
    for (condition, kind, layout, clock), by_seed in sorted(cell.items()):
        rs = list(by_seed.values())
        answered = [r["score"] for r in rs if r["answer"] is not None]
        levels.setdefault(condition, {}).setdefault(f"{kind}/{layout}", {})[clock] = {
            "accuracy": round(mean(r["score"] for r in rs), 6),
            "answered": round(len(answered) / len(rs), 6),
            "accuracy_when_answered": round(mean(answered), 6) if answered else None,
            "ignitions": round(mean(r["ignitions"] for r in rs), 4),
            "broadcasts": round(mean(r["broadcasts"] for r in rs), 4),
        }
    out: dict[str, Any] = {"levels": levels, "controls": {}, "main": {}, "report_only": {}}
    for kind, layout in CELLS:
        out["controls"][f"{kind}/{layout}"] = {
            c: controls(rows, kind, layout, c) for c in ("current", "F3f")
        }
    for a, b in (("F3f", "current"), ("F3b", "current"), ("F3f", "F3b")):
        block = {f"{k}/{lay}": summary_of(diffs("main", k, lay, a, b)) for k, lay in CELLS}
        for k in t.KINDS:
            both = [d for lay in t.LAYOUTS for d in diffs("main", k, lay, a, b)]
            block[k] = summary_of(both)
        out["main"][f"{a}-{b}"] = block
    for condition in ("unrelated", "resend", *VARIANTS):
        out["report_only"][condition] = {
            k: summary_of(
                [d for lay in t.LAYOUTS for d in diffs(condition, k, lay, "F3f", "current")]
            )
            for k in (("live",) if condition == "resend" else t.KINDS)
        }

    f = out["main"]["F3f-current"]
    main_levels = levels["main"]
    v = {
        "V1_above_chance": all(
            main_levels[f"{k}/{lay}"]["current"]["accuracy"] >= t.CHANCE[k] + 0.15
            for k, lay in CELLS
        ),
        "V2_controls_at_chance": all(d <= 0.03 for d in control_distances(out["controls"])),
        "V3_mostly_answered": all(
            main_levels[f"{k}/{lay}"][c]["answered"] >= 0.5 for k, lay in CELLS for c in CLOCKS
        ),
    }
    d = {
        "D1_each_kind_ci_low_at_least_margin": all(f[k]["ci95"][0] >= MARGIN for k in t.KINDS),
        "D2_no_cell_clearly_below_margin": all(
            f[f"{k}/{lay}"]["ci95"][1] >= MARGIN for k, lay in CELLS
        ),
    }
    valid = all(v.values())
    out["decision"] = {
        **v,
        **d,
        "margin": MARGIN,
        "verdict": "invalid_task" if not valid else ("pass" if all(d.values()) else "fail"),
    }
    return out


def metrics(s: dict[str, Any]) -> dict[str, float]:
    m: dict[str, float] = {}
    for k in t.KINDS:
        f = s["main"]["F3f-current"][k]
        m[f"f3f_ws_{k}_accuracy_diff"] = f["mean_diff"]
        m[f"f3f_ws_{k}_accuracy_diff_ci_low"] = f["ci95"][0]
        m[f"f3b_ws_{k}_accuracy_diff"] = s["main"]["F3b-current"][k]["mean_diff"]
        m[f"f3f_ws_unrelated_{k}_accuracy_diff"] = s["report_only"]["unrelated"][k]["mean_diff"]
        for clock in CLOCKS:
            m[f"{clock.lower()}_ws_{k}_accuracy"] = mean(
                s["levels"]["main"][f"{k}/{lay}"][clock]["accuracy"] for lay in t.LAYOUTS
            )
    m["f3f_ws_resend_live_accuracy_diff"] = s["report_only"]["resend"]["live"]["mean_diff"]
    m["ws_controls_max_distance_from_chance"] = max(control_distances(s["controls"]))
    m["f3f_ws_broadcasts_ratio_vs_current"] = mean(
        c["F3f"]["broadcasts"] for c in s["levels"]["main"].values()
    ) / mean(c["current"]["broadcasts"] for c in s["levels"]["main"].values())
    return {k: round(float(v), 6) for k, v in m.items()}


def write_result(
    out: Path,
    command: str,
    rows: list[dict[str, Any]],
    s: dict[str, Any],
    m: dict[str, float],
    seeds: list[int],
    config: dict[str, Any],
) -> None:
    out.mkdir(parents=True, exist_ok=True)
    data = b"".join(
        (json.dumps(r, sort_keys=True, separators=(",", ":")) + "\n").encode() for r in rows
    )
    with (
        open(out / "raw_rows.jsonl.gz", "wb") as raw,
        gzip.GzipFile("", "wb", fileobj=raw, mtime=0) as fh,
    ):
        fh.write(data)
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
        "command": command,
        "commit": commit,
        "seeds": seeds,
        "config": {
            **config,
            "raw_sha256_uncompressed": hashlib.sha256(data).hexdigest(),
            "python": platform.python_version(),
            "platform": platform.platform(),
        },
        "metrics": m,
        "raw": [f"{rel}/raw_rows.jsonl.gz"],
        "created": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
    }
    (out / "result.json").write_text(
        json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    out = args.out if args.out.is_absolute() else ROOT / args.out
    with ProcessPoolExecutor(args.workers) as pool:
        rows = [r for part in pool.map(run_job, jobs()) for r in part]
    s = summarize(rows)
    s["status"] = "EXPLORATORY / NON_EVIDENTIARY"
    m = metrics(s)
    write_result(
        out,
        "python research/ignition-stability/code/ws_compare.py --out {out}",
        rows,
        s,
        m,
        [MAIN_SEEDS[0], MAIN_SEEDS[-1]],
        {
            "clocks": CLOCKS,
            "seed_ranges": {
                "main": [MAIN_SEEDS[0], MAIN_SEEDS[-1]],
                "unrelated_and_resend": [TILT_SEEDS[0], TILT_SEEDS[-1]],
                "variants": [VARIANT_SEEDS[0], VARIANT_SEEDS[-1]],
            },
            "variants": sorted(VARIANTS),
            "bootstrap": {"resamples": BOOT, "rng_seed": 0},
        },
    )
    print(json.dumps(s["decision"], indent=1))
    print(json.dumps(m, indent=1))


if __name__ == "__main__":
    main()
