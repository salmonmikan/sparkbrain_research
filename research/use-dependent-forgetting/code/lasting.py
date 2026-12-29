"""use-dependent-forgetting, experiment 10: does the different answer last an hour without input?

    python research/use-dependent-forgetting/code/lasting.py --out research/use-dependent-forgetting/results/exp10

Experiment 9 asked the field ten minutes after the last poke. Here one and the same life is asked
after 10, 30 and 60 minutes, in the same way (``response.py``): copies of the moment are poked at
the often and at the rarely poked place, the life itself gets no input and keeps learning. The
10 minute answers are the yardstick for the later ones, within each life.
Plan and lines: ../notes/exp10_plan_20261229.md. About ten minutes on four cores. ``--check``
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

import response  # noqa: E402
from fast import FastLive  # noqa: E402
from idle_scan import TRACE_LINE  # noqa: E402
from input_use import GAIN  # noqa: E402
from life import EVERY_MS, PROBE_MS, ROOT, SETTLE_MS, events, noise_seed, side_edges  # noqa: E402
from other_fields import ARMS, LINE, OWN, SHAPES, SIDES, load  # noqa: E402
from poke_count import NEAR_ROWS, choose, own  # noqa: E402
from refill import R  # noqa: E402
from response import FIELD, FIELDS, HALF, N_POKES, PROBE_EVERY_MS, PROBES, WAYS, Key  # noqa: E402
from rule import UsePlasticity, UseRule  # noqa: E402
from run import _rel  # noqa: E402

MINUTES = (10, 30, 60)  # since the last poke
RATE_MS = 60_000  # the field's own firing: the last minute before each check
KEEP = 0.5  # line 2: after an hour at least this part of the 10 minute difference is left
FIRING = 0.8  # line 6: firing, as a part of the field without learning


def job(key: Key) -> dict[str, Any]:
    topology, arm, seed, history = key
    shape, rule = SHAPES[FIELD], ARMS[arm]
    asking = PROBES * PROBE_EVERY_MS
    total = SETTLE_MS + N_POKES * EVERY_MS + MINUTES[-1] * 60_000 + asking + PROBE_MS
    mech = None if rule is None else UsePlasticity(UseRule(**rule))
    live = FastLive(shape.physics(exc_gain=GAIN), noise_seed(seed), mech, total, topology, shape)
    live.run(SETTLE_MS)
    for schedule in events(seed, history, N_POKES, shape):
        live.inject(schedule)
        live.run(EVERY_MS)
    last_poke = live.t - EVERY_MS
    sides = side_edges(history, GAIN, topology, shape)
    row: dict[str, Any] = dict(zip(FIELDS, key, strict=True))
    row["at"] = {}
    for minute in MINUTES:
        trace = live.run(last_poke + minute * 60_000 - live.t)
        now: dict[str, Any] = {
            "rate_hz": round(float(trace[-RATE_MS:].mean() * 1000 / live.n), 5),
        }
        for side, edges in zip(("often", "rare"), sides, strict=True):
            now[f"weight_{side}"] = round(float(live.rel()[edges].mean()), 5)
        now["kept"], now["reset"] = [], []
        for _ in range(PROBES):
            now["kept"].append(response.answers(live, False))
            if rule is not None:
                now["reset"].append(response.answers(live, True))
            live.run(PROBE_EVERY_MS)
        row["at"][str(minute)] = now
    return row


def at_minute(rows: list[dict[str, Any]], minute: int) -> list[dict[str, Any]]:
    """The rows of experiment 9's form, as they stood at one check."""
    return [{k: r[k] for k in FIELDS} | r["at"][str(minute)] for r in rows]


def metrics_from(rows: list[dict[str, Any]], ts: list[int]) -> dict[str, float]:
    m: dict[str, float] = {}
    then = {n: at_minute(rows, n) for n in MINUTES}
    for n in MINUTES:
        m |= {f"m{n}_{k}": v for k, v in response.metrics_from(then[n], ts).items()}
    idx = np.random.default_rng(8).integers(0, len(ts), (4000, len(ts)))

    def put(key: str, v: np.ndarray) -> None:
        low, high = np.quantile(v[idx].mean(axis=1), [0.025, 0.975])
        m.update({key: v.mean(), f"{key}_low": low, f"{key}_high": high,
                  f"{key}_min": v.min(), f"{key}_max": v.max()})  # fmt: skip

    at = {(w, n): response.table(then[n], w, ts) for w in WAYS for n in MINUTES}
    first = MINUTES[0]
    for n in MINUTES:
        part = at[R, n]["rate_hz"] / at["off", n]["rate_hz"]
        put(f"m{n}_firing_part", part)
        m[f"m{n}_wirings_firing"] = (part >= FIRING).sum()
        if n == first:
            continue
        for w in WAYS:
            for k in ("often", "rare", "diff", "deep_diff", "weight_gap", "guess_one", "rate_hz"):
                put(f"{w}_m{n}_minus_m{first}_{k}", at[w, n][k] - at[w, first][k])
        left = at[R, n]["diff"] / at[R, first]["diff"]
        put(f"{R}_m{n}_diff_left", left)
        m[f"{R}_m{n}_wirings_diff_left"] = (left >= KEEP).sum()
    return {k: round(float(v), 4) for k, v in m.items()}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--check", action="store_true", help="recalculate --out from its raw file")
    parser.add_argument("--first-wiring", type=int, default=901)
    parser.add_argument("--first-seed", type=int, default=2200)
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
    # an hour of noise takes long to draw: all lives of a seed go to one worker, which keeps it
    keys = [(t, a, s, h) for s in seeds for t in ts for a in ("off", R) for h in SIDES]
    with Pool(args.jobs) as pool:
        rows = pool.map(job, keys, chunksize=len(keys) // len(seeds))
    args.out.mkdir(parents=True, exist_ok=True)
    with gzip.GzipFile(args.out / "raw_rows.jsonl.gz", "wb", mtime=0) as f:
        for r in rows:
            f.write((json.dumps(r) + "\n").encode())
    metrics = metrics_from(rows, ts)
    summary = {}
    for n in MINUTES:
        for w in WAYS:
            values = response.table(at_minute(rows, n), w, ts)
            summary[f"{w}_{n}min"] = {
                f"t{t}": {k: round(float(v[i]), 4) for k, v in values.items()}
                for i, t in enumerate(ts)
            }
    text = json.dumps(summary, indent=1)
    (args.out / "summary.json").write_text(text + "\n", encoding="utf-8")
    record = {
        "schema": "sparkbrain-result/1",
        "theme": "use-dependent-forgetting",
        "agent": "claude-duet",
        "command": "python research/use-dependent-forgetting/code/lasting.py --out {out} "
        f"--first-wiring {args.first_wiring} --first-seed {args.first_seed} --seeds {args.seeds}",
        "commit": head or "unknown",
        "seeds": seeds,
        "config": {
            "shape": vars(SHAPES[FIELD]),
            "topologies": ts,
            "skipped": skipped,
            "own_connections_at_least": OWN,
            "pokes": N_POKES,
            "rule": ARMS[R],
            "gain": GAIN,
            "check_minutes": MINUTES,
            "rate_ms": RATE_MS,
            "probes": PROBES,
            "probe_every_ms": PROBE_EVERY_MS,
            "probe_ms": PROBE_MS,
            "deep_from_row": NEAR_ROWS,
            "lives": len(keys),
            "noise_seed": "5000 + seed",
            "lines": {"rare_part": HALF, "guess": TRACE_LINE, "diff_left": KEEP,
                      "firing": FIRING, "wirings": LINE},
        },
        "metrics": metrics,
        "raw": [_rel(args.out / "raw_rows.jsonl.gz")],
        "created": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
    }  # fmt: skip
    text = json.dumps(record, indent=2, ensure_ascii=False)
    (args.out / "result.json").write_text(text + "\n", encoding="utf-8")

    def show(k: str) -> str:
        return f"{metrics[k]:.2f} [{metrics[k + '_low']:.2f}, {metrics[k + '_high']:.2f}]"

    for n in MINUTES:
        good = f"({metrics[f'm{n}_wirings_firing']:.0f})"
        print(f"{n} min: firing", show(f"m{n}_firing_part"), good)
        for w in WAYS:
            p = f"m{n}_{w}"
            print(" ", w, *(f"{k} {show(f'{p}_{k}')}" for k in ("often", "rare", "diff")),
                  f"rare<=half {metrics[f'{p}_wirings_rare_half']:.0f}",
                  *(f"{k} {show(f'{p}_{k}')} ({metrics[f'{p}_wirings_{k}']:.0f})"
                    for k in ("guess_one", "guess_all")),
                  "gap", show(f"{p}_weight_gap"))  # fmt: skip
    for k in metrics:
        if ("_minus_" in k or k.endswith("_left")) and f"{k}_low" in metrics:
            print("  ", k, show(k))
    print(f"{len(keys)} lives in {time.time() - started:.0f} s -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
