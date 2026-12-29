"""use-dependent-forgetting, experiment 8: does the difference come back when the input reaches deep?

    python research/use-dependent-forgetting/code/deep_poke.py --out research/use-dependent-forgetting/results/exp8

Experiment 7 found that in larger fields the often/rare difference is missing in the connections
far from the receptors, which a poke hardly uses. Here every poke also hits units of three
deeper rows at the same moment, in the columns of the poked place ("deep"). Beside it: pokes at the
receptors only ("entrance"), and the same deeper rows hit in the middle columns whichever place
is poked ("middle": as much input as "deep", but none that belongs to a place).
The connections read out are the ones of experiments 6 and 7: a place's own, by a poke at the
receptors of the untouched field. ``stim`` reads out the ones the arm's own input uses instead.
A wiring is the unit: its lives are averaged first.
Plan and lines: ../notes/exp8_plan_20261229.md. ``--check`` recalculates every number from the
raw file.
"""  # noqa: E501

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import subprocess
import sys
import time
from functools import cache
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from fast import FastLive  # noqa: E402
from input_use import GAIN, GAP_LINE  # noqa: E402
from life import OTHER, PLACES, PROBE_MS, ROOT, life  # noqa: E402
from other_fields import ARMS, LINE, OWN, SHAPES, SIDES, WIRINGS, load  # noqa: E402
from poke_count import END, NEAR_ROWS, choose, own, parts  # noqa: E402
from refill import R  # noqa: E402
from rule import UsePlasticity, UseRule  # noqa: E402
from run import _rel  # noqa: E402

from sparkbrain.runtime import poke  # noqa: E402

FIELDS_OF = ("16x16", "32x16")
DEEP_ROWS = (4, 8, 12)
POKED = ("entrance", "deep", "middle")
PARTS = ("all", "near", "far", "stim")
N_POKES, UNUSED = 20, 2
Key = tuple[str, int, str, int, str]  # shape, topology, what is poked, seed, history
FIELDS = ("shape", "topology", "poked", "seed", "history")


def units(name: str, poked: str) -> dict[str, tuple[int, ...]]:
    """The units hit by a poke at each place (row * width + column)."""
    shape = SHAPES[name]
    w = shape.width
    out = {}
    for place in PLACES:
        top = shape.place(place)
        first = (w - len(top)) // 2  # as many units as a place has, so the input is the same size
        middle = tuple(range(first, first + len(top)))
        columns = {"entrance": (), "deep": top, "middle": middle}[poked]
        out[place] = top + tuple(row * w + x for row in DEEP_ROWS for x in columns)
    return out


@cache
def stim_edges(name: str, topology: int, poked: str, place: str) -> np.ndarray:
    """Connections whose ends co-fire when this arm's poke hits a fresh field without noise."""
    shape = SHAPES[name]
    quiet = shape.physics(exc_gain=GAIN, noise_rate_hz=0.0)
    live = FastLive(quiet, 0, None, PROBE_MS, topology, shape)
    live.inject(poke(units(name, poked)[place]))
    live.run(PROBE_MS)
    return live.cofired() > 0


def job(key: Key) -> dict[str, Any]:
    name, topology, poked, seed, history = key
    r = life(seed, history, lambda: UsePlasticity(UseRule(**ARMS[R])), n=N_POKES, gain=GAIN,
             checks=(END,), topology=topology, shape=SHAPES[name],
             at=units(name, poked))  # fmt: skip
    w, used = r[f"w_{END}"], r["use_0"]
    row: dict[str, Any] = dict(zip(FIELDS, key, strict=True))
    row["rate_hz"], row["peak_rate"] = round(r["rates_hz"][-1], 5), round(r["peak_rate"], 4)
    a, b = (stim_edges(name, topology, poked, p) for p in (history, OTHER[history]))
    for part, sides in {**parts(name, topology, history), "stim": (a & ~b, b & ~a)}.items():
        for side, edges in zip(("often", "rare"), sides, strict=True):
            row[f"{part}_{side}"] = round(float(w[edges].mean()), 5)
            row[f"{part}_{side}_use"] = round(float(used[edges].mean()), 4)
            row[f"{part}_{side}_unused"] = round(float((used[edges] < UNUSED).mean()), 4)
    return row


def table(rows: list[dict[str, Any]], name: str, poked: str, ts: list[int]) -> dict[str, Any]:
    """measure -> one value per wiring."""
    pick = [[r for r in rows if (r["shape"], r["poked"], r["topology"]) == (name, poked, t)]
            for t in ts]  # fmt: skip
    keys = [k for k in pick[0][0] if k not in FIELDS]
    out = {k: np.array([np.mean([r[k] for r in rs]) for rs in pick]) for k in keys}
    out["peak_rate"] = np.array([max(r["peak_rate"] for r in rs) for rs in pick])
    for part in PARTS:
        out[f"{part}_gap"] = out[f"{part}_often"] - out[f"{part}_rare"]
    return out


def metrics_from(rows: list[dict[str, Any]], wirings: dict[str, list[int]]) -> dict[str, float]:
    m: dict[str, float] = {}
    idx = np.random.default_rng(7).integers(0, WIRINGS, (4000, WIRINGS))

    def put(key: str, v: np.ndarray) -> None:
        low, high = np.quantile(v[idx].mean(axis=1), [0.025, 0.975])
        m.update({key: v.mean(), f"{key}_low": low, f"{key}_high": high,
                  f"{key}_min": v.min(), f"{key}_max": v.max()})  # fmt: skip

    for n, ts in wirings.items():
        at = {p: table(rows, n, p, ts) for p in POKED}
        for p, values in at.items():
            for k, v in values.items():
                put(f"{n}_{p}_{k}", v)
            for part in PARTS:
                m[f"{n}_{p}_wirings_{part}_gap"] = (values[f"{part}_gap"] >= GAP_LINE).sum()
        for a, b in (("deep", "entrance"), ("middle", "entrance"), ("deep", "middle")):
            for k in at[a]:
                if k.endswith(("_gap", "_often", "_rare")) or k == "rate_hz":
                    put(f"{n}_{a}_minus_{b}_{k}", at[a][k] - at[b][k])
    return {k: round(float(v), 4) for k, v in m.items()}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--check", action="store_true", help="recalculate --out from its raw file")
    parser.add_argument("--shapes", nargs="+", choices=FIELDS_OF, default=list(FIELDS_OF))
    parser.add_argument("--first-wiring", type=int, default=501)
    parser.add_argument("--first-seed", type=int, default=1800)
    parser.add_argument("--seeds", type=int, default=6)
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
    own("16x8", 41)  # compiles fast.c once, before the workers start
    with Pool(args.jobs) as pool:
        chosen = pool.starmap(choose, [(n, args.first_wiring) for n in args.shapes])
        wirings = {n: taken for n, (taken, _) in zip(args.shapes, chosen, strict=True)}
        keys = [(n, t, p, s, h) for n, ts in wirings.items() for t in ts for s in seeds
                for p in POKED for h in SIDES]  # fmt: skip
        big = sorted(range(len(keys)), key=lambda i: -SHAPES[keys[i][0]].width)
        done = pool.map(job, [keys[i] for i in big], chunksize=2)
        rows = [r for _, r in sorted(zip(big, done, strict=True), key=lambda x: x[0])]
    args.out.mkdir(parents=True, exist_ok=True)
    with gzip.GzipFile(args.out / "raw_rows.jsonl.gz", "wb", mtime=0) as f:
        for r in rows:
            f.write((json.dumps(r) + "\n").encode())
    metrics = metrics_from(rows, wirings)
    summary: dict[str, Any] = {}
    for n, ts in wirings.items():
        for p in POKED:
            values = table(rows, n, p, ts)
            summary[f"{n}_{p}"] = {
                f"t{t}": {k: round(float(v[i]), 4) for k, v in values.items()}
                for i, t in enumerate(ts)
            }
    text = json.dumps(summary, indent=1)
    (args.out / "summary.json").write_text(text + "\n", encoding="utf-8")
    record = {
        "schema": "sparkbrain-result/1",
        "theme": "use-dependent-forgetting",
        "agent": "claude-duet",
        "command": "python research/use-dependent-forgetting/code/deep_poke.py --out {out} "
        f"--shapes {' '.join(args.shapes)} --first-wiring {args.first_wiring} "
        f"--first-seed {args.first_seed} --seeds {args.seeds}",
        "commit": head or "unknown",
        "seeds": seeds,
        "config": {
            "shapes": {n: vars(SHAPES[n]) for n in args.shapes},
            "pokes": N_POKES,
            "poked_units": {n: {p: units(n, p) for p in POKED} for n in args.shapes},
            "topologies": wirings,
            "skipped": {n: s for n, (_, s) in zip(args.shapes, chosen, strict=True)},
            "own_connections_at_least": OWN,
            "near_rows": NEAR_ROWS,
            "rule": ARMS[R],
            "gain": GAIN,
            "check_ms": END,
            "lives": len(keys),
            "noise_seed": "5000 + seed",
            "lines": {"gap": GAP_LINE, "wirings": LINE},
        },
        "metrics": metrics,
        "raw": [_rel(args.out / "raw_rows.jsonl.gz")],
        "created": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
    }
    text = json.dumps(record, indent=2, ensure_ascii=False)
    (args.out / "result.json").write_text(text + "\n", encoding="utf-8")
    for n in wirings:
        for p in POKED:
            gaps = " ".join(
                f"{part} {metrics[f'{n}_{p}_{part}_gap']:.2f} "
                f"({metrics[f'{n}_{p}_wirings_{part}_gap']:.0f})"
                for part in PARTS
            )
            print(f"{n} {p:8} gap {gaps} firing {metrics[f'{n}_{p}_rate_hz']:.2f}")
        for a, b in (("deep", "entrance"), ("deep", "middle")):
            for part in PARTS:
                k = f"{n}_{a}_minus_{b}_{part}_gap"
                print(f"  {a} - {b} {part}: {metrics[k]:+.3f} "
                      f"[{metrics[k + '_low']:+.3f}, {metrics[k + '_high']:+.3f}]")  # fmt: skip
    print(f"{len(keys)} lives in {time.time() - started:.0f} s -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
