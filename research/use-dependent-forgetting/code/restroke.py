"""use-dependent-forgetting, experiment 13: do strokes now and then keep the strong answer?

    python research/use-dependent-forgetting/code/restroke.py --out research/use-dependent-forgetting/results/exp13

As experiment 12 (others.py): 20 strokes one way, ten minutes in which another input comes every
0.5 s, then frozen copies of the moment are stroked once in each direction. New: in some lives the
stroke of the first 20 comes again in the place of one of the other inputs, every 60 s or every 2 s.
"only" lives get those later strokes but not the first 20, "off" lives do not learn.
Every life gets 1199 inputs in the ten minutes, "quiet" none.
Plan and lines: ../notes/exp13_plan_20261229.md. About six minutes on four cores. ``--check``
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
    unpack,
)
from fast import FastLive  # noqa: E402
from idle_scan import TRACE_LINE  # noqa: E402
from input_use import GAIN  # noqa: E402
from life import EVERY_MS, PROBE_MS, ROOT, SETTLE_MS, events, noise_seed  # noqa: E402
from other_fields import ARMS, LINE, OWN, SHAPES, load  # noqa: E402
from others import answers, others, table  # noqa: E402
from poke_count import END, choose, own  # noqa: E402
from refill import R  # noqa: E402
from rule import UsePlasticity, UseRule  # noqa: E402
from run import _rel  # noqa: E402

GAP = 500
KINDS = ("poke", "both")
# life -> learning rule, kind of the other inputs, strokes at the start, s between later strokes
LIVES: dict[str, tuple[str, str | None, int, int]] = {"quiet": (R, None, N_STROKES, 0)}
for _k in KINDS:
    LIVES |= {
        f"{_k}_none": (R, _k, N_STROKES, 0),
        f"{_k}_60s": (R, _k, N_STROKES, 60),
        f"{_k}_2s": (R, _k, N_STROKES, 2),
        f"{_k}_only_2s": (R, _k, 0, 2),
        f"{_k}_off_2s": ("off", _k, N_STROKES, 2),
    }
TILT = "same_minus_opposite"


def later(every_s: int) -> set[int]:
    """The slots (one every ``GAP`` ms) in which the stroke comes instead of another input.
    The last one comes ``every_s`` before the asking."""
    step = every_s * 1000 // GAP
    return set(range(step, END // GAP, step)) if step else set()


def job(key: Key) -> dict[str, Any]:
    topology, seed, history = key
    shape = SHAPES[FIELD]
    total = SETTLE_MS + N_STROKES * EVERY_MS + END + PROBES * PROBE_EVERY_MS + PROBE_MS
    row: dict[str, Any] = dict(zip(FIELDS, key, strict=True))
    first = events(seed, history, N_STROKES, shape)
    for name, (arm, kind, n_first, every_s) in LIVES.items():
        mech = None if ARMS[arm] is None else UsePlasticity(UseRule(**ARMS[arm]))
        physics = shape.physics(exc_gain=GAIN)
        live = FastLive(physics, noise_seed(seed), mech, total, topology, shape)
        live.run(SETTLE_MS)
        before = live.rel()
        for schedule in first:
            if n_first:
                live.inject(schedule)
            live.run(EVERY_MS)
        if kind is None:
            trace = live.run(END - EVERY_MS)
        else:
            again, parts = later(every_s), []
            for slot, schedule in enumerate(others(kind, GAP, seed), start=1):
                live.inject(first[0] if slot in again else schedule)
                parts.append(live.run(GAP))
            trace = np.concatenate(parts)
        if len(trace) != END - EVERY_MS:
            raise ValueError("the asking would not come at the same time in every life")
        got: dict[str, Any] = {"rate_hz": round(float(trace[-RATE_MS:].mean() * 1000 / live.n), 5)}
        if arm == R:
            got["change"] = [round(float(c), 3) for c in live.rel() - before]
        got["spikes"] = []
        for _ in range(PROBES):
            got["spikes"].append(answers(live))
            live.run(PROBE_EVERY_MS)
        row[name] = got
    return row


def sides(
    rows: list[dict[str, Any]], ts: list[int], lives: dict[str, Any] = LIVES
) -> dict[str, np.ndarray]:
    """Added after the main run: the two halves of "same minus opposite", one value per wiring.
    Spikes that a stroke in the learned / the opposite direction adds to those without a stroke."""
    out: dict[str, np.ndarray] = {}
    for name in lives:
        got: dict[tuple[str, int], list[float]] = {}
        for r in rows:
            asks = np.array([[sum(unpack(s)) for s in p] for p in r[name]["spikes"]], float)
            nothing, *both = asks.mean(axis=0)
            learned = WAYS_TO_STROKE.index(r["history"])
            got.setdefault(("same", r["topology"]), []).append(both[learned] - nothing)
            got.setdefault(("opposite", r["topology"]), []).append(both[1 - learned] - nothing)
        for side in ("same", "opposite"):
            out[f"{name}_{side}"] = np.array([np.mean(got[side, t]) for t in ts])
    return out


def metrics_from(rows: list[dict[str, Any]], ts: list[int]) -> dict[str, float]:
    m: dict[str, float] = {}
    idx = np.random.default_rng(8).integers(0, len(ts), (4000, len(ts)))

    def put(key: str, v: np.ndarray) -> None:
        low, high = np.quantile(v[idx].mean(axis=1), [0.025, 0.975])
        m.update({key: v.mean(), f"{key}_low": low, f"{key}_high": high,
                  f"{key}_min": v.min(), f"{key}_max": v.max()})  # fmt: skip

    at = table(rows, ts, LIVES) | sides(rows, ts)
    for k, v in at.items():
        put(k, v)
        if k.endswith(("_all", "_one", "_by_quiet", "_wiring")):
            m[f"wirings_{k}"] = (v >= TRACE_LINE).sum()
        elif k.endswith(TILT):
            m[f"wirings_{k}"] = (v > 0).sum()
    for kind in KINDS:
        off, none = f"{kind}_off_2s", f"{kind}_none"
        for name in (none, f"{kind}_60s", f"{kind}_2s", f"{kind}_only_2s"):
            for k in ("all", TILT):
                put(f"{name}_minus_off_{k}", at[f"{name}_{k}"] - at[f"{off}_{k}"])
                put(f"quiet_minus_{name}_{k}", at[f"quiet_{k}"] - at[f"{name}_{k}"])
                if name != none:
                    put(f"{name}_minus_none_{k}", at[f"{name}_{k}"] - at[f"{none}_{k}"])
            put(f"{name}_unasked_part", at[f"{name}_unasked"] / at[f"{off}_unasked"])
            m[f"{name}_tilt_left"] = at[f"{name}_{TILT}"].mean() / at[f"quiet_{TILT}"].mean()
            for side in ("same", "opposite"):
                put(f"{name}_minus_quiet_{side}", at[f"{name}_{side}"] - at[f"quiet_{side}"])
        # what the first 20 strokes add when the later ones come anyway
        for k in ("all", TILT):
            put(f"{kind}_2s_minus_only_{k}", at[f"{kind}_2s_{k}"] - at[f"{kind}_only_2s_{k}"])
    return {k: round(float(v), 4) for k, v in m.items()}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--check", action="store_true", help="recalculate --out from its raw file")
    parser.add_argument("--first-wiring", type=int, default=1501)
    parser.add_argument("--first-seed", type=int, default=2800)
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
    values = table(rows, ts, LIVES) | sides(rows, ts)
    summary = {
        f"t{t}": {k: round(float(v[i]), 4) for k, v in values.items()} for i, t in enumerate(ts)
    }
    text = json.dumps(summary, indent=1)
    (args.out / "summary.json").write_text(text + "\n", encoding="utf-8")
    record = {
        "schema": "sparkbrain-result/1",
        "theme": "use-dependent-forgetting",
        "agent": "claude-duet",
        "command": "python research/use-dependent-forgetting/code/restroke.py --out {out} "
        f"--first-wiring {args.first_wiring} --first-seed {args.first_seed} --seeds {args.seeds}",
        "commit": head or "unknown",
        "seeds": seeds,
        "config": {
            "shape": vars(SHAPES[FIELD]),
            "topologies": ts,
            "skipped": skipped,
            "own_connections_at_least": OWN,
            "strokes": N_STROKES,
            "rule": ARMS[R],
            "gain": GAIN,
            "check_ms": END,
            "rate_ms": RATE_MS,
            "gap_ms": GAP,
            "lives_per_key": {k: list(v) for k, v in LIVES.items()},
            "later_strokes": {k: len(later(v[3])) for k, v in LIVES.items()},
            "others_seed": "120000 + seed",
            "probes": PROBES,
            "probe_every_ms": PROBE_EVERY_MS,
            "probe_ms": PROBE_MS,
            "lives": len(LIVES) * len(keys),
            "noise_seed": "5000 + seed",
            "lines": {"guess": TRACE_LINE, "firing": FIRING, "wirings": LINE},
        },
        "metrics": metrics,
        "raw": [_rel(args.out / "raw_rows.jsonl.gz")],
        "created": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
    }
    text = json.dumps(record, indent=2, ensure_ascii=False)
    (args.out / "result.json").write_text(text + "\n", encoding="utf-8")

    def show(k: str) -> str:
        return f"{metrics[k]:.2f} [{metrics[k + '_low']:.2f}, {metrics[k + '_high']:.2f}]"

    for name, (arm, *_) in LIVES.items():
        parts = ("all", "one", *(("by_quiet", "wiring") if arm == R else ()), TILT)
        print(name, *(f"{k} {show(f'{name}_{k}')} ({metrics[f'wirings_{name}_{k}']:.0f})"
                      for k in parts), *(f"{k} {show(f'{name}_{k}')}"
                      for k in ("answer", "same", "opposite")))  # fmt: skip
    for k in metrics:
        if f"{k}_low" in metrics and ("_minus_" in k.replace(TILT, "") or k.endswith("_part")):
            print("  ", k, show(k))
        elif k.endswith("_left"):
            print("  ", k, f"{metrics[k]:.2f}")
    print(f"{len(LIVES) * len(keys)} lives in {time.time() - started:.0f} s -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
