"""use-dependent-forgetting, experiment 9: does the field answer the frequent place differently?

    python research/use-dependent-forgetting/code/response.py --out research/use-dependent-forgetting/results/exp9

Every often/rare difference so far was read from the connections. Here the field itself is asked:
ten minutes after 18 pokes at one place and 2 at the other, both places are poked again, each in a
copy of the same moment, and the spikes of the next 100 ms are counted. A third copy is not poked;
what a poke adds is the answer. The same place is compared with itself, in lives where it was the
frequent one and in lives where it was the rare one, so how a place is wired does not matter.
Beside the recommended rule: no learning, and copies whose connections are put back to where they
started (everything else kept), to see whether the difference sits in the connections.
Plan and lines: ../notes/exp9_plan_20261229.md. Two to three minutes on four cores. ``--check``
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

from fast import FastLive  # noqa: E402
from idle_scan import TRACE_LINE  # noqa: E402
from input_use import GAIN  # noqa: E402
from life import (  # noqa: E402
    EVERY_MS,
    OTHER,
    PROBE_MS,
    ROOT,
    SETTLE_MS,
    events,
    noise_seed,
    side_edges,
    spots,
)
from other_fields import ARMS, LINE, OWN, SHAPES, SIDES, load  # noqa: E402
from poke_count import END, NEAR_ROWS, choose, own  # noqa: E402
from refill import R  # noqa: E402
from rule import UsePlasticity, UseRule  # noqa: E402
from run import _rel  # noqa: E402

from sparkbrain.runtime import poke  # noqa: E402

FIELD = "16x8"
N_POKES, PROBES, PROBE_EVERY_MS = 20, 16, 1000
HALF = 0.5  # line 1: the answer to the rare place is at most this part of the frequent one's
# "reset" is not an arm of its own: copies of the lives of R, with the starting connections
WAYS = {"off": ("off", "kept"), R: (R, "kept"), "reset": (R, "reset")}
Key = tuple[int, str, int, str]  # topology, arm, seed, history
FIELDS = ("topology", "arm", "seed", "history")


def answers(live: FastLive, reset: bool) -> list[list[int]]:
    """Spikes of the next 100 ms, all units and the deeper half: no poke, left, right."""
    shape = SHAPES[FIELD]
    out = []
    for place in (None, *SIDES):
        twin = live.twin()
        if reset:
            twin.set_rel(np.ones(len(live.pick)))
        if place is not None:
            twin.inject(poke(spots(shape)[place]))
        twin.run(PROBE_MS)
        out.append([int(twin.counts.sum()), int(twin.counts[NEAR_ROWS * shape.width :].sum())])
    return out


def job(key: Key) -> dict[str, Any]:
    topology, arm, seed, history = key
    shape, rule = SHAPES[FIELD], ARMS[arm]
    total = SETTLE_MS + N_POKES * EVERY_MS + END + PROBES * PROBE_EVERY_MS + PROBE_MS
    mech = None if rule is None else UsePlasticity(UseRule(**rule))
    live = FastLive(shape.physics(exc_gain=GAIN), noise_seed(seed), mech, total, topology, shape)
    live.run(SETTLE_MS)
    for schedule in events(seed, history, N_POKES, shape):
        live.inject(schedule)
        live.run(EVERY_MS)
    trace = live.run(END - EVERY_MS)  # END counts from the last poke
    row: dict[str, Any] = dict(zip(FIELDS, key, strict=True))
    row["rate_hz"] = round(float(trace.mean() * 1000 / live.n), 5)
    for side, edges in zip(
        ("often", "rare"), side_edges(history, GAIN, topology, shape), strict=True
    ):
        row[f"weight_{side}"] = round(float(live.rel()[edges].mean()), 5)
    row["kept"], row["reset"] = [], []
    for _ in range(PROBES):
        row["kept"].append(answers(live, False))
        if rule is not None:
            row["reset"].append(answers(live, True))
        live.run(PROBE_EVERY_MS)
    return row


def table(rows: list[dict[str, Any]], way: str, ts: list[int]) -> dict[str, np.ndarray]:
    """measure -> one value per wiring: its lives (seed x history) are averaged first."""
    arm, copy = WAYS[way]
    out: dict[str, list[float]] = {}
    for t in ts:
        got: dict[str, list[float]] = {}
        for r in rows:
            if (r["topology"], r["arm"]) != (t, arm):
                continue
            spikes = np.array(r[copy], dtype=float)  # probe x (none, left, right) x (all, deep)
            added = {p: spikes[:, 1 + i] - spikes[:, 0] for i, p in enumerate(SIDES)}
            often, rare = added[r["history"]], added[OTHER[r["history"]]]
            for i, part in enumerate(("", "deep_")):
                got.setdefault(f"{part}often", []).append(often[:, i].mean())
                got.setdefault(f"{part}rare", []).append(rare[:, i].mean())
            d = often[:, 0] - rare[:, 0]
            got.setdefault("guess_one", []).append(((d > 0) + 0.5 * (d == 0)).mean())
            got.setdefault("guess_all", []).append((d.mean() > 0) + 0.5 * (d.mean() == 0))
            got.setdefault("weight_gap", []).append(r["weight_often"] - r["weight_rare"])
            got.setdefault("rate_hz", []).append(r["rate_hz"])
        for k, v in got.items():
            out.setdefault(k, []).append(float(np.mean(v)))
    done = {k: np.array(v) for k, v in out.items()}
    for part in ("", "deep_"):
        done[f"{part}diff"] = done[f"{part}often"] - done[f"{part}rare"]
    return done


def metrics_from(rows: list[dict[str, Any]], ts: list[int]) -> dict[str, float]:
    m: dict[str, float] = {}
    idx = np.random.default_rng(8).integers(0, len(ts), (4000, len(ts)))

    def put(key: str, v: np.ndarray) -> None:
        low, high = np.quantile(v[idx].mean(axis=1), [0.025, 0.975])
        m.update({key: v.mean(), f"{key}_low": low, f"{key}_high": high,
                  f"{key}_min": v.min(), f"{key}_max": v.max()})  # fmt: skip

    at = {w: table(rows, w, ts) for w in WAYS}
    for w, values in at.items():
        for k, v in values.items():
            put(f"{w}_{k}", v)
        m[f"{w}_rare_part"] = values["rare"].mean() / values["often"].mean()
        m[f"{w}_wirings_rare_half"] = (values["rare"] <= HALF * values["often"]).sum()
        for g in ("guess_one", "guess_all"):
            m[f"{w}_wirings_{g}"] = (values[g] >= TRACE_LINE).sum()
    for a, b in ((R, "off"), (R, "reset"), ("reset", "off")):
        for k in ("often", "rare", "diff", "deep_often", "deep_rare", "deep_diff"):
            put(f"{a}_minus_{b}_{k}", at[a][k] - at[b][k])
    m["corr_weight_gap_diff"] = np.corrcoef(at[R]["weight_gap"], at[R]["diff"])[0, 1]
    return {k: round(float(v), 4) for k, v in m.items()}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--check", action="store_true", help="recalculate --out from its raw file")
    parser.add_argument("--first-wiring", type=int, default=701)
    parser.add_argument("--first-seed", type=int, default=2000)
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
    keys = [(t, a, s, h) for t in ts for s in seeds for a in ("off", R) for h in SIDES]
    with Pool(args.jobs) as pool:
        rows = pool.map(job, keys, chunksize=4)
    args.out.mkdir(parents=True, exist_ok=True)
    with gzip.GzipFile(args.out / "raw_rows.jsonl.gz", "wb", mtime=0) as f:
        for r in rows:
            f.write((json.dumps(r) + "\n").encode())
    metrics = metrics_from(rows, ts)
    summary = {}
    for w in WAYS:
        values = table(rows, w, ts)
        summary[w] = {
            f"t{t}": {k: round(float(v[i]), 4) for k, v in values.items()} for i, t in enumerate(ts)
        }
    text = json.dumps(summary, indent=1)
    (args.out / "summary.json").write_text(text + "\n", encoding="utf-8")
    record = {
        "schema": "sparkbrain-result/1",
        "theme": "use-dependent-forgetting",
        "agent": "claude-duet",
        "command": "python research/use-dependent-forgetting/code/response.py --out {out} "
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
            "check_ms": END,
            "probes": PROBES,
            "probe_every_ms": PROBE_EVERY_MS,
            "probe_ms": PROBE_MS,
            "deep_from_row": NEAR_ROWS,
            "lives": len(keys),
            "noise_seed": "5000 + seed",
            "lines": {"rare_part": HALF, "guess": TRACE_LINE, "wirings": LINE},
        },
        "metrics": metrics,
        "raw": [_rel(args.out / "raw_rows.jsonl.gz")],
        "created": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
    }
    text = json.dumps(record, indent=2, ensure_ascii=False)
    (args.out / "result.json").write_text(text + "\n", encoding="utf-8")

    def show(k: str) -> str:
        return f"{metrics[k]:.2f} [{metrics[k + '_low']:.2f}, {metrics[k + '_high']:.2f}]"

    for w in WAYS:
        print(w, *(f"{k} {show(f'{w}_{k}')}" for k in ("often", "rare", "diff", "deep_diff")),
              f"rare<=half {metrics[f'{w}_wirings_rare_half']:.0f}")  # fmt: skip
        print("  ", *(f"{k} {show(f'{w}_{k}')} ({metrics[f'{w}_wirings_{k}']:.0f})"
                      for k in ("guess_one", "guess_all")))  # fmt: skip
    for k in metrics:
        if "_minus_" in k and f"{k}_low" in metrics:
            print("  ", k, show(k))
    print("corr", metrics["corr_weight_gap_diff"], "gap", show(f"{R}_weight_gap"))
    print(f"{len(keys)} lives in {time.time() - started:.0f} s -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
