"""use-dependent-forgetting, experiment 6: does the refill rule work in fields of another size or density?

    python research/use-dependent-forgetting/code/other_fields.py --out research/use-dependent-forgetting/results/exp6

Experiment 5 found that the refill rule keeps both the often/rare difference and the field's
own firing, on 16 wirings of one size and one density. Here the same two measurements in
smaller and larger fields and with fewer or more connections per unit, on wirings not used
before, and in the runtime's own shape beside them. A wiring is the unit: its lives are averaged
first. In some wirings a place has (almost) no connections of its own, so there is nothing to
compare; those are skipped by a rule that looks only at the untouched field (``choose``).
Plan and lines: ../notes/exp6_plan_20261229.md. ``--check`` recalculates every number from the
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
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from input_use import GAIN, GAP_LINE, RATE_LINE  # noqa: E402
from life import ROOT, life, side_edges  # noqa: E402
from refill import ARMS as REFILL_ARMS  # noqa: E402
from refill import R  # noqa: E402
from rule import UsePlasticity, UseRule  # noqa: E402
from run import FADED, _rel  # noqa: E402
from shapes import Shape  # noqa: E402

SHAPES = {
    "16x8": Shape(),
    "8x8": Shape(8, 8),
    "16x16": Shape(16, 16),
    "32x16": Shape(32, 16),
    "sparse": Shape(radius=1.0),
    "dense": Shape(radius=2.0),
    "denser": Shape(radius=2.3),
    "dense_raw": Shape(radius=2.0, matched=False),
}
ARMS = {"off": None, R: REFILL_ARMS[R]}
SIDES = ("left", "right")  # which place is poked 18 times; the other one twice
CHECKS = (180_000, 300_000, 600_000)
OWN = 10  # each place needs this many connections of its own
WIRINGS, LINE = 8, 6
Key = tuple[str, int, str, int, str]  # shape, topology, arm, seed, history


def own(name: str, topology: int) -> int:
    """Connections the place with the fewer has to itself, in the untouched field."""
    return min(int(side.sum()) for side in side_edges("left", GAIN, topology, SHAPES[name]))


def choose(name: str, first: int, count: int = WIRINGS) -> tuple[list[int], list[int]]:
    """The first ``count`` wirings from ``first`` on that can be measured, and those skipped."""
    taken, skipped, t = [], [], first
    while len(taken) < count:
        (taken if own(name, t) >= OWN else skipped).append(t)
        t += 1
    return taken, skipped


def job(key: Key) -> dict[str, Any]:
    name, topology, arm, seed, history = key
    rule, shape = ARMS[arm], SHAPES[name]
    r = life(seed, history, lambda: None if rule is None else UsePlasticity(UseRule(**rule)),
             n=20, gain=GAIN, checks=CHECKS, topology=topology, shape=shape)  # fmt: skip
    row = dict(zip(("shape", "topology", "arm", "seed", "history"), key, strict=True))
    row["settle_rate_hz"] = round(r["settle_rate_hz"], 5)
    row["rates_hz"] = [round(x, 5) for x in r["rates_hz"]]
    row["peak_rate"] = round(r["peak_rate"], 4)
    for side, edges in zip(("often", "rare"), side_edges(history, GAIN, topology, shape),
                           strict=True):  # fmt: skip
        row[side] = [round(float(r[f"w_{ms}"][edges].mean()), 5) for ms in CHECKS]
    row["gone"] = [round(float((r[f"w_{ms}"] < FADED).mean()), 4) for ms in CHECKS]
    return row


def per_wiring(rows: list[dict[str, Any]], name: str, topologies: list[int]) -> dict[str, Any]:
    """measure -> one value per wiring, in the order of ``topologies``."""
    seeds = sorted({r["seed"] for r in rows})
    at = {tuple(r[k] for k in ("shape", "topology", "arm", "seed", "history")): r for r in rows}

    def grid(arm: str, what: str) -> np.ndarray:  # wiring x life (x check)
        return np.array([[at[name, t, arm, s, h][what] for s in seeds for h in SIDES]
                         for t in topologies])  # fmt: skip

    off, rate = grid("off", "rates_hz"), grid(R, "rates_hz")
    often, rare, gone = (grid(R, k) for k in ("often", "rare", "gone"))
    out = {"off_rate_hz": off[..., -1].mean(axis=1), "peak_rate": grid(R, "peak_rate").max(axis=1)}
    for i, ms in enumerate(CHECKS):
        out[f"rate_part_{ms}"] = (rate / off)[..., i].mean(axis=1)
        out[f"weight_gap_{ms}"] = (often - rare)[..., i].mean(axis=1)
        out[f"often_weight_{ms}"] = often[..., i].mean(axis=1)
        out[f"rare_weight_{ms}"] = rare[..., i].mean(axis=1)
        out[f"gone_{ms}"] = gone[..., i].mean(axis=1)
    return out


def metrics_from(rows: list[dict[str, Any]], wirings: dict[str, list[int]]) -> dict[str, float]:
    m: dict[str, float] = {}
    for name, ts in wirings.items():
        values = per_wiring(rows, name, ts)
        idx = np.random.default_rng(6).integers(0, len(ts), (4000, len(ts)))
        for k, v in values.items():
            low, high = np.quantile(v[idx].mean(axis=1), [0.025, 0.975])
            m |= {f"{name}_{k}": v.mean(), f"{name}_{k}_low": low, f"{name}_{k}_high": high,
                  f"{name}_{k}_min": v.min(), f"{name}_{k}_max": v.max()}  # fmt: skip
        gap = values[f"weight_gap_{CHECKS[-1]}"] >= GAP_LINE
        rate = values[f"rate_part_{CHECKS[-1]}"] >= RATE_LINE
        m |= {f"{name}_wirings_gap": gap.sum(), f"{name}_wirings_rate": rate.sum(),
              f"{name}_wirings_both": (gap & rate).sum()}  # fmt: skip
    return {k: round(float(v), 4) for k, v in m.items()}


def load(out: Path) -> list[dict[str, Any]]:
    with gzip.open(out / "raw_rows.jsonl.gz", "rt") as f:
        return [json.loads(line) for line in f]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--check", action="store_true", help="recalculate --out from its raw file")
    parser.add_argument("--shapes", nargs="+", choices=SHAPES, default=list(SHAPES))
    parser.add_argument("--first-wiring", type=int, default=101)
    parser.add_argument("--first-seed", type=int, default=1400)
    parser.add_argument("--seeds", type=int, default=8)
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
        keys = [(n, t, a, s, h) for n, ts in wirings.items() for t in ts for s in seeds
                for a in ARMS for h in SIDES]  # fmt: skip
        rows = pool.map(job, keys, chunksize=2 * len(ARMS))
    args.out.mkdir(parents=True, exist_ok=True)
    with gzip.GzipFile(args.out / "raw_rows.jsonl.gz", "wb", mtime=0) as f:
        for r in rows:
            f.write((json.dumps(r) + "\n").encode())
    metrics = metrics_from(rows, wirings)
    summary = {
        n: {f"t{t}": {k: round(float(v[i]), 4) for k, v in per_wiring(rows, n, ts).items()}
            | {"own_connections": own(n, t)} for i, t in enumerate(ts)}
        for n, ts in wirings.items()
    }  # fmt: skip
    text = json.dumps(summary, indent=1)
    (args.out / "summary.json").write_text(text + "\n", encoding="utf-8")
    record = {
        "schema": "sparkbrain-result/1",
        "theme": "use-dependent-forgetting",
        "agent": "claude-duet",
        "command": "python research/use-dependent-forgetting/code/other_fields.py --out {out} "
        f"--shapes {' '.join(args.shapes)} --first-wiring {args.first_wiring} "
        f"--first-seed {args.first_seed} --seeds {args.seeds}",
        "commit": head or "unknown",
        "seeds": seeds,
        "config": {
            "shapes": {n: vars(SHAPES[n]) for n in args.shapes},
            "topologies": wirings,
            "skipped": {n: s for n, (_, s) in zip(args.shapes, chosen, strict=True)},
            "own_connections_at_least": OWN,
            "arms": ARMS,
            "gain": GAIN,
            "checks_ms": list(CHECKS),
            "lives": len(keys),
            "noise_seed": "5000 + seed",
            "lines": {"gap": GAP_LINE, "rate_part": RATE_LINE, "wirings": LINE},
        },
        "metrics": metrics,
        "raw": [_rel(args.out / "raw_rows.jsonl.gz")],
        "created": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
    }
    text = json.dumps(record, indent=2, ensure_ascii=False)
    (args.out / "result.json").write_text(text + "\n", encoding="utf-8")
    for n in wirings:
        g, p = f"{n}_weight_gap_600000", f"{n}_rate_part_600000"
        print(f"{n:10} gap {metrics[g]:.2f} [{metrics[g + '_min']:.2f}] "
              f"firing {metrics[p]:.2f} [{metrics[p + '_min']:.2f}] "
              f"wirings gap/firing/both {metrics[f'{n}_wirings_gap']:.0f} "
              f"{metrics[f'{n}_wirings_rate']:.0f} {metrics[f'{n}_wirings_both']:.0f} "
              f"skipped {record['config']['skipped'][n]}")  # fmt: skip
    print(f"{len(keys)} lives in {time.time() - started:.0f} s -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
