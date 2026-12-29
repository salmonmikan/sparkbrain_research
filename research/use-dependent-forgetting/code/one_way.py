"""use-dependent-forgetting, experiment 14: a rule in which the way back does not grow along

    python research/use-dependent-forgetting/code/one_way.py --out research/use-dependent-forgetting/results/exp14

As experiment 12 (others.py): 20 strokes one way, ten minutes with or without another input every
0.5 s, then frozen copies of the moment are stroked once in each direction. Two questions. Does the
difference between the learned direction and the other shrink because the other catches up (seen
after the fact in experiment 13)? And does it stay when, of two connections that join the same two
units, the less used one grows more slowly (``rival`` in rule.py)?
What the new rule may cost is measured too: lives that are stroked 20 times one way and then 20
times the other way ("turned"), and lives with an often and a rarely poked place.
Plan and lines: ../notes/exp14_plan_20261229.md. About ten minutes on four cores. ``--check``
recalculates every number from the raw file.
"""  # noqa: E501

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import subprocess
import sys
import time
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from direction import (  # noqa: E402
    FIELD,
    FIELDS,
    FIRING,
    N_STROKES,
    PROBE_EVERY_MS,
    PROBES,
    RATE_MS,
    WAYS_TO_STROKE,
    Key,
    pack,
    unpack,
)
from fast import FastLive  # noqa: E402
from idle_scan import TRACE_LINE  # noqa: E402
from input_use import GAIN  # noqa: E402
from life import (  # noqa: E402
    EVERY_MS,
    PROBE_MS,
    ROOT,
    SETTLE_MS,
    events,
    life,
    noise_seed,
    side_edges,
)
from other_fields import ARMS, LINE, OWN, SHAPES, load  # noqa: E402
from others import ASKS, answers, others, table  # noqa: E402
from poke_count import END, choose, own  # noqa: E402
from refill import R  # noqa: E402
from restroke import TILT, sides  # noqa: E402
from rule import UsePlasticity, UseRule  # noqa: E402
from run import _rel  # noqa: E402

GAP, GAP_LINE, KEEP = 500, 0.2, 0.9
KINDS = ("poke", "both")
RULES = {"now": ARMS[R], "one_way": ARMS[R] | {"rival": 2.0}, "off": None}
WHAT = {"now": ("quiet", *KINDS, "turned"), "one_way": ("quiet", *KINDS, "turned"),
        "off": ("quiet", *KINDS)}  # fmt: skip
# today's rule, after other inputs: these connections put back to where the quiet life has them
SWAPS = ("back", "straight", "there")
PLACE = dict(zip(WAYS_TO_STROKE, ("left", "right"), strict=True))


def swapped(live: FastLive, quiet: np.ndarray, sign: int) -> dict[str, list[str]]:
    toward = sign * live.columns
    groups = {"back": toward < 0, "straight": toward == 0, "there": toward > 0}
    out = {}
    for name in SWAPS:
        rel, spikes = np.where(groups[name], quiet, live.rel()), []
        for schedule in ASKS:
            twin = live.twin()
            twin.set_rel(rel)
            if schedule is not None:
                twin.inject(schedule)
            twin.run(PROBE_MS)
            spikes.append(pack(twin.counts))
        out[name] = spikes
    return out


def job(key: Key) -> dict[str, Any]:
    topology, seed, history = key
    shape = SHAPES[FIELD]
    total = SETTLE_MS + 2 * N_STROKES * EVERY_MS + END + PROBES * PROBE_EVERY_MS + PROBE_MS
    row: dict[str, Any] = dict(zip(FIELDS, key, strict=True))
    turn = WAYS_TO_STROKE[1 - WAYS_TO_STROKE.index(history)]
    quiet = np.ones(0)
    for rule, kinds in WHAT.items():
        for kind in kinds:
            settings = RULES[rule]
            mech = None if settings is None else UsePlasticity(UseRule(**settings))
            physics = shape.physics(exc_gain=GAIN)
            live = FastLive(physics, noise_seed(seed), mech, total, topology, shape)
            live.run(SETTLE_MS)
            before = live.rel()
            todo = events(seed, history, N_STROKES, shape)
            if kind == "turned":
                todo = todo + events(seed, turn, N_STROKES, shape)
            for schedule in todo:
                live.inject(schedule)
                live.run(EVERY_MS)
            if kind in KINDS:
                parts = []
                for schedule in others(kind, GAP, seed):
                    live.inject(schedule)
                    parts.append(live.run(GAP))
                trace = np.concatenate(parts)
            else:
                trace = live.run(END - EVERY_MS)
            if len(trace) != END - EVERY_MS:
                raise ValueError("the asking would not come at the same time in every life")
            rate = float(trace[-RATE_MS:].mean() * 1000 / live.n)
            got: dict[str, Any] = {"rate_hz": round(rate, 5), "spikes": []}
            if settings is not None:
                got["change"] = [round(float(c), 3) for c in live.rel() - before]
            if (rule, kind) == ("now", "quiet"):
                quiet = live.rel()
            swaps: dict[str, list[list[str]]] = {s: [] for s in SWAPS}
            for _ in range(PROBES):
                got["spikes"].append(answers(live))
                if rule == "now" and kind in KINDS:
                    sign = 1 if history == "forward" else -1
                    for s, spikes in swapped(live, quiet, sign).items():
                        swaps[s].append(spikes)
                live.run(PROBE_EVERY_MS)
            row[f"{rule}_{kind}"] = got
            if swaps["back"]:
                row |= {f"{rule}_{kind}_{s}": {"spikes": v} for s, v in swaps.items()}
    place = PLACE[history]
    for rule in ("now", "one_way"):
        arm = RULES[rule]
        r = life(seed, place, lambda arm=arm: UsePlasticity(UseRule(**arm)), n=N_STROKES,
                 gain=GAIN, checks=(END,), topology=topology, shape=shape)  # fmt: skip
        often, rare = side_edges(place, GAIN, topology, shape)
        row[f"places_{rule}"] = [round(float(r[f"w_{END}"][e].mean()), 5) for e in (often, rare)]
    return row


def after(rows: list[dict[str, Any]], ts: list[int]) -> dict[str, np.ndarray]:
    """Added after the main run, to see why the direction became harder to guess. ``apart``: how far
    the answers of the two histories lie from each other, over the spread between lives of one
    history (squared, summed over units). ``moved``: mean change of the weights since the start for
    connections against / straight / along the learned direction (1 = the starting weight)."""
    out: dict[str, list[float]] = {}
    mech = UsePlasticity(UseRule(**ARMS[R]))
    for t in ts:
        field = FastLive(SHAPES[FIELD].physics(exc_gain=GAIN), 0, mech, 1, t, SHAPES[FIELD])
        for name in (f"{rule}_{k}" for rule in ("now", "one_way") for k in ("quiet", *KINDS)):
            answer, moved = [], []
            for h, sign in zip(WAYS_TO_STROKE, (1, -1), strict=True):
                mine = [r[name] for r in rows if (r["topology"], r["history"]) == (t, h)]
                x = [np.array([[unpack(s) for s in p] for p in r["spikes"]], float) for r in mine]
                answer.append(np.array([(a[:, 1:] - a[:, :1]).mean(axis=0).ravel() for a in x]))
                toward, change = sign * field.columns, np.array([r["change"] for r in mine])
                groups = (toward < 0, toward == 0, toward > 0)
                moved.append([change[:, g].mean() for g in groups])
            spread = sum(a.var(axis=0, ddof=1) for a in answer)
            # what chance alone would put between the two averages is taken off
            between = (answer[0].mean(axis=0) - answer[1].mean(axis=0)) ** 2
            between = between - spread / len(answer[0])
            out.setdefault(f"{name}_apart", []).append(between.sum() / (spread.sum() / 2))
            for g, v in zip(SWAPS, np.mean(moved, axis=0), strict=True):
                out.setdefault(f"{name}_moved_{g}", []).append(v)
    return {k: np.array(v, float) for k, v in out.items()}


def values(rows: list[dict[str, Any]], ts: list[int]) -> dict[str, np.ndarray]:
    """measure -> one value per wiring."""
    out = after(rows, ts)
    for rule, kinds in WHAT.items():
        # table() wants to know which lives learned; the first one is the yardstick "by_quiet"
        lives = {f"{rule}_{k}": ("off" if rule == "off" else R,) for k in kinds}
        out |= table(rows, ts, lives) | sides(rows, ts, lives)
    out |= sides(rows, ts, {f"now_{k}_{s}": () for k in KINDS for s in SWAPS})
    for rule in ("now", "one_way"):
        gaps = [[r[f"places_{rule}"] for r in rows if r["topology"] == t] for t in ts]
        out[f"{rule}_gap"] = np.array([np.mean([a - b for a, b in g]) for g in gaps])
        out[f"{rule}_turned_later"] = -out[f"{rule}_turned_{TILT}"]
    return out


def metrics_from(rows: list[dict[str, Any]], ts: list[int]) -> dict[str, float]:
    m: dict[str, float] = {}
    idx = np.random.default_rng(8).integers(0, len(ts), (4000, len(ts)))

    def put(key: str, v: np.ndarray) -> None:
        low, high = np.quantile(v[idx].mean(axis=1), [0.025, 0.975])
        m.update({key: v.mean(), f"{key}_low": low, f"{key}_high": high,
                  f"{key}_min": v.min(), f"{key}_max": v.max()})  # fmt: skip

    at = values(rows, ts)
    for k, v in at.items():
        put(k, v)
        if k.endswith(("_all", "_one", "_by_quiet", "_wiring")):
            m[f"wirings_{k}"] = (v >= TRACE_LINE).sum()
        elif k.endswith((TILT, "_later")):
            m[f"wirings_{k}"] = (v > 0).sum()
        elif k.endswith("_gap"):
            m[f"wirings_{k}"] = (v >= GAP_LINE).sum()
    for kind in KINDS:
        for rule in ("now", "one_way"):
            me, still = f"{rule}_{kind}", f"{rule}_quiet"
            rise = at[f"{me}_opposite"] - at[f"{still}_opposite"]
            fall = at[f"{still}_same"] - at[f"{me}_same"]
            put(f"{me}_opposite_rise", rise)
            put(f"{me}_same_fall", fall)
            put(f"{me}_rise_minus_fall", rise - fall)
            for k in ("all", TILT):
                put(f"{me}_minus_off_{k}", at[f"{me}_{k}"] - at[f"off_{kind}_{k}"])
            m[f"{me}_tilt_left"] = at[f"{me}_{TILT}"].mean() / at[f"{still}_{TILT}"].mean()
        for s in SWAPS:
            for side in ("same", "opposite"):
                k = f"now_{kind}_{s}_{side}"
                put(f"{k}_minus_unswapped", at[k] - at[f"now_{kind}_{side}"])
    for kind in ("quiet", *KINDS):
        for k in ("all", "one", TILT, "same", "opposite"):
            put(f"rule_{kind}_{k}", at[f"one_way_{kind}_{k}"] - at[f"now_{kind}_{k}"])
        put(f"one_way_{kind}_same_part", at[f"one_way_{kind}_same"] / at[f"now_{kind}_same"])
        for rule in ("now", "one_way"):
            put(f"{rule}_{kind}_unasked_part",
                at[f"{rule}_{kind}_unasked"] / at[f"off_{kind}_unasked"])  # fmt: skip
    for k in ("turned_later", "gap", *(f"{k}_apart" for k in ("quiet", *KINDS))):
        put(f"rule_{k}", at[f"one_way_{k}"] - at[f"now_{k}"])
    return {k: round(float(v), 4) for k, v in m.items()}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--check", action="store_true", help="recalculate --out from its raw file")
    parser.add_argument("--first-wiring", type=int, default=1701)
    parser.add_argument("--first-seed", type=int, default=3000)
    parser.add_argument("--seeds", type=int, default=12)
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args(argv)
    if args.check:
        want = json.loads((args.out / "result.json").read_text(encoding="utf-8"))
        got = metrics_from(load(args.out), want["config"]["topologies"])
        same = sum(got.get(k) == v for k, v in want["metrics"].items())
        print(f"{same} of {len(want['metrics'])} metrics recalculated")
        return int(got != want["metrics"])
    git = ["git", "rev-parse", "--short", "HEAD"]
    head = subprocess.run(git, cwd=ROOT, capture_output=True, text=True).stdout.strip()
    seeds, started = list(range(args.first_seed, args.first_seed + args.seeds)), time.time()
    own(FIELD, 41)  # compiles fast.c once, before the workers start
    ts, skipped = choose(FIELD, args.first_wiring)
    # drawing the noise takes long: the lives of a seed go to one worker, which keeps it
    keys = [(t, s, h) for s in seeds for t in ts for h in WAYS_TO_STROKE]
    with Pool(args.jobs) as pool:
        rows = pool.map(job, keys, chunksize=len(keys) // len(seeds))
    args.out.mkdir(parents=True, exist_ok=True)
    with gzip.GzipFile(args.out / "raw_rows.jsonl.gz", "wb", mtime=0) as f:
        for r in rows:
            f.write((json.dumps(r) + "\n").encode())
    metrics = metrics_from(rows, ts)
    at = values(rows, ts)
    summary = {f"t{t}": {k: round(float(v[i]), 4) for k, v in at.items()} for i, t in enumerate(ts)}
    text = json.dumps(summary, indent=1)
    (args.out / "summary.json").write_text(text + "\n", encoding="utf-8")
    record = {
        "schema": "sparkbrain-result/1",
        "theme": "use-dependent-forgetting",
        "agent": "claude-duet",
        "command": "python research/use-dependent-forgetting/code/one_way.py --out {out} "
        f"--first-wiring {args.first_wiring} --first-seed {args.first_seed} --seeds {args.seeds}",
        "commit": head or "unknown",
        "seeds": seeds,
        "config": {
            "shape": vars(SHAPES[FIELD]),
            "topologies": ts,
            "skipped": skipped,
            "own_connections_at_least": OWN,
            "strokes": N_STROKES,
            "rules": RULES,
            "lives_per_key": {k: list(v) for k, v in WHAT.items()},
            "gain": GAIN,
            "check_ms": END,
            "rate_ms": RATE_MS,
            "gap_ms": GAP,
            "others_seed": "120000 + seed",
            "probes": PROBES,
            "probe_every_ms": PROBE_EVERY_MS,
            "probe_ms": PROBE_MS,
            "lives": (sum(map(len, WHAT.values())) + 2) * len(keys),
            "noise_seed": "5000 + seed",
            "lines": {"guess": TRACE_LINE, "firing": FIRING, "wirings": LINE, "gap": GAP_LINE,
                      "learned_answer_kept": KEEP},
        },
        "metrics": metrics,
        "raw": [_rel(args.out / "raw_rows.jsonl.gz")],
        "created": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
    }  # fmt: skip
    text = json.dumps(record, indent=2, ensure_ascii=False)
    (args.out / "result.json").write_text(text + "\n", encoding="utf-8")
    for k, v in metrics.items():
        if f"{k}_low" in metrics:
            n = metrics.get(f"wirings_{k}")
            print(f"{k:44} {v:8.3f} [{metrics[k + '_low']:.3f}, {metrics[k + '_high']:.3f}]"
                  + ("" if n is None else f" ({n:.0f})"))  # fmt: skip
        elif k.endswith("_left"):
            print(f"{k:44} {v:8.3f}")
    print(f"{record['config']['lives']} lives in {time.time() - started:.0f} s -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
