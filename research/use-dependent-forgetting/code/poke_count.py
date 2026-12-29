"""use-dependent-forgetting, experiment 7: why is the often/rare difference weaker in some fields?

    python research/use-dependent-forgetting/code/poke_count.py --out research/use-dependent-forgetting/results/exp7

Experiment 6 found a weaker difference in larger and in sparser fields, and the often poked
place's connections were used less often there. Here the number of pokes at the often poked
place is varied (the other place is always poked twice), and each life is also read out by how
far from the receptors a connection starts and by how often the rule counted it as used.
A wiring is the unit: its lives are averaged first.
Plan and lines: ../notes/exp7_plan_20261229.md. ``--check`` recalculates every number from the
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
from life import N_RARE, ROOT, life, side_edges  # noqa: E402
from other_fields import ARMS, LINE, OWN, SHAPES, SIDES, WIRINGS, load  # noqa: E402
from refill import R  # noqa: E402
from rule import UsePlasticity, UseRule  # noqa: E402
from run import _rel  # noqa: E402

BASE, WEAK = "16x8", ("16x16", "32x16", "sparse")
POKES = {BASE: (9, 18, 36, 72)} | dict.fromkeys(WEAK, (18, 36, 72))
END = 600_000
NEAR_ROWS = 4  # near: the connection starts in one of the first four rows
BINS = (0, 2, 4, 8, 12, 16, 24, 32, 48, 1e9)  # counted use
PARTS = ("all", "near", "far")
Key = tuple[str, int, int, int, str]  # shape, topology, pokes, seed, history
FIELDS = ("shape", "topology", "pokes", "seed", "history")


@cache
def parts(name: str, topology: int, history: str) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """part -> own connections of the often and of the rarely poked place."""
    shape = SHAPES[name]
    rows = FastLive(shape.physics(exc_gain=GAIN), 0, None, 1, topology, shape).rows
    often, rare = side_edges(history, GAIN, topology, shape)
    near = rows < NEAR_ROWS
    return {"all": (often, rare), "near": (often & near, rare & near),
            "far": (often & ~near, rare & ~near)}  # fmt: skip


def own(name: str, topology: int) -> int:
    """The smallest number of own connections, over the two places and near and far."""
    p = parts(name, topology, "left")
    return min(int(side.sum()) for part in ("near", "far") for side in p[part])


def choose(name: str, first: int) -> tuple[list[int], list[int]]:
    """The first wirings from ``first`` on that can be measured, and those skipped."""
    taken, skipped, t = [], [], first
    while len(taken) < WIRINGS:
        (taken if own(name, t) >= OWN else skipped).append(t)
        t += 1
    return taken, skipped


def job(key: Key) -> dict[str, Any]:
    name, topology, pokes, seed, history = key
    r = life(seed, history, lambda: UsePlasticity(UseRule(**ARMS[R])), n=pokes + N_RARE,
             gain=GAIN, checks=(END,), topology=topology, shape=SHAPES[name])  # fmt: skip
    w, used = r[f"w_{END}"], r["use_0"]
    row: dict[str, Any] = dict(zip(FIELDS, key, strict=True))
    row["rate_hz"], row["peak_rate"] = round(r["rates_hz"][-1], 5), round(r["peak_rate"], 4)
    for part, sides in parts(name, topology, history).items():
        for side, edges in zip(("often", "rare"), sides, strict=True):
            row[f"{part}_{side}"] = round(float(w[edges].mean()), 5)
            row[f"{part}_{side}_use"] = round(float(used[edges].mean()), 4)
            row[f"{part}_{side}_unused"] = round(float((used[edges] < BINS[1]).mean()), 4)
    often = parts(name, topology, history)["all"][0]
    at = np.digitize(used[often], BINS) - 1
    row["bin_n"] = np.bincount(at, minlength=len(BINS) - 1).tolist()
    row["bin_w"] = np.bincount(at, w[often], minlength=len(BINS) - 1).round(4).tolist()
    return row


def table(rows: list[dict[str, Any]], name: str, pokes: int, ts: list[int]) -> dict[str, Any]:
    """measure -> one value per wiring (for the bins: one row per wiring)."""
    pick = [[r for r in rows if (r["shape"], r["pokes"], r["topology"]) == (name, pokes, t)]
            for t in ts]  # fmt: skip
    keys = [k for k in pick[0][0] if k not in FIELDS]
    out = {k: np.array([np.mean([r[k] for r in rs], axis=0) for rs in pick]) for k in keys}
    out["peak_rate"] = np.array([max(r["peak_rate"] for r in rs) for rs in pick])
    for part in PARTS:
        out[f"{part}_gap"] = out[f"{part}_often"] - out[f"{part}_rare"]
    out["near_minus_far"] = out["near_gap"] - out["far_gap"]
    return out


def shortfall(base: dict[str, Any], here: dict[str, Any], i: Any, j: Any) -> tuple[float, float]:
    """How much weaker the often poked place's connections are than in the runtime's field:
    as they are, and if the field's connections had been used as often as the runtime's."""
    bn, bw = base["bin_n"][i].sum(axis=0), base["bin_w"][i].sum(axis=0)
    n, w = here["bin_n"][j].sum(axis=0), here["bin_w"][j].sum(axis=0)
    both = (bn > 0) & (n > 0)
    share = bn[both] / bn[both].sum()
    equal = float(share @ (bw[both] / bn[both] - w[both] / n[both]))
    return float(bw.sum() / bn.sum() - w.sum() / n.sum()), equal


def metrics_from(rows: list[dict[str, Any]], wirings: dict[str, list[int]]) -> dict[str, float]:
    m: dict[str, float] = {}
    idx = np.random.default_rng(7).integers(0, WIRINGS, (4000, WIRINGS))
    idx2 = np.random.default_rng(8).integers(0, WIRINGS, (4000, WIRINGS))

    def put(key: str, v: np.ndarray) -> None:
        low, high = np.quantile(v[idx].mean(axis=1), [0.025, 0.975])
        m.update({key: v.mean(), f"{key}_low": low, f"{key}_high": high,
                  f"{key}_min": v.min(), f"{key}_max": v.max()})  # fmt: skip

    at = {(n, p): table(rows, n, p, ts) for n, ts in wirings.items() for p in POKES[n]}
    for (n, p), values in at.items():
        for k, v in values.items():
            if v.ndim == 1:
                put(f"{n}_p{p}_{k}", v)
        for part in PARTS:
            m[f"{n}_p{p}_wirings_{part}_gap"] = (values[f"{part}_gap"] >= GAP_LINE).sum()
        if p != 18:
            for k in ("all_gap", "all_often", "all_rare", "near_gap", "far_gap"):
                put(f"{n}_p{p}_minus_p18_{k}", values[k] - at[n, 18][k])
    if BASE in wirings:
        for n in (w for w in WEAK if w in wirings):
            a, b = at[BASE, 18], at[n, 18]
            every = slice(None)
            boot = np.array([shortfall(a, b, i, j) for i, j in zip(idx, idx2, strict=True)])
            for c, what in enumerate(("as_is", "equal_use")):
                low, high = np.quantile(boot[:, c], [0.025, 0.975])
                m |= {f"{n}_shortfall_{what}": shortfall(a, b, every, every)[c],
                      f"{n}_shortfall_{what}_low": low,
                      f"{n}_shortfall_{what}_high": high}  # fmt: skip
    return {k: round(float(v), 4) for k, v in m.items()}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--check", action="store_true", help="recalculate --out from its raw file")
    parser.add_argument("--shapes", nargs="+", choices=POKES, default=list(POKES))
    parser.add_argument("--first-wiring", type=int, default=301)
    parser.add_argument("--first-seed", type=int, default=1600)
    parser.add_argument("--seeds", type=int, default=4)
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
    own(BASE, 41)  # compiles fast.c once, before the workers start
    with Pool(args.jobs) as pool:
        chosen = pool.starmap(choose, [(n, args.first_wiring) for n in args.shapes])
        wirings = {n: taken for n, (taken, _) in zip(args.shapes, chosen, strict=True)}
        keys = [(n, t, p, s, h) for n, ts in wirings.items() for t in ts for s in seeds
                for p in POKES[n] for h in SIDES]  # fmt: skip
        big = sorted(range(len(keys)), key=lambda i: -SHAPES[keys[i][0]].height)
        done = pool.map(job, [keys[i] for i in big], chunksize=2)
        rows = [r for _, r in sorted(zip(big, done, strict=True), key=lambda x: x[0])]
    args.out.mkdir(parents=True, exist_ok=True)
    with gzip.GzipFile(args.out / "raw_rows.jsonl.gz", "wb", mtime=0) as f:
        for r in rows:
            f.write((json.dumps(r) + "\n").encode())
    metrics = metrics_from(rows, wirings)
    summary: dict[str, Any] = {}
    for n, ts in wirings.items():
        for p in POKES[n]:
            values = table(rows, n, p, ts)
            summary[f"{n}_p{p}"] = {
                f"t{t}": {k: round(float(v[i]), 4) for k, v in values.items() if v.ndim == 1}
                for i, t in enumerate(ts)
            }
    text = json.dumps(summary, indent=1)
    (args.out / "summary.json").write_text(text + "\n", encoding="utf-8")
    record = {
        "schema": "sparkbrain-result/1",
        "theme": "use-dependent-forgetting",
        "agent": "claude-duet",
        "command": "python research/use-dependent-forgetting/code/poke_count.py --out {out} "
        f"--shapes {' '.join(args.shapes)} --first-wiring {args.first_wiring} "
        f"--first-seed {args.first_seed} --seeds {args.seeds}",
        "commit": head or "unknown",
        "seeds": seeds,
        "config": {
            "shapes": {n: vars(SHAPES[n]) for n in args.shapes},
            "pokes_often": {n: POKES[n] for n in args.shapes},
            "pokes_rare": N_RARE,
            "topologies": wirings,
            "skipped": {n: s for n, (_, s) in zip(args.shapes, chosen, strict=True)},
            "own_connections_at_least": OWN,
            "near_rows": NEAR_ROWS,
            "use_bins": BINS[:-1],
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
        for p in POKES[n]:
            g = {k: metrics[f"{n}_p{p}_{k}"] for k in ("all_often", "all_rare", "rate_hz")}
            gaps = " ".join(
                f"{part} {metrics[f'{n}_p{p}_{part}_gap']:.2f} "
                f"({metrics[f'{n}_p{p}_wirings_{part}_gap']:.0f})"
                for part in PARTS
            )
            print(f"{n:7} pokes {p:2} often {g['all_often']:.2f} rare {g['all_rare']:.2f} "
                  f"gap {gaps} firing {g['rate_hz']:.2f}")  # fmt: skip
        if f"{n}_shortfall_as_is" in metrics:
            print(f"{n:7} shortfall {metrics[f'{n}_shortfall_as_is']:.3f} "
                  f"at equal use {metrics[f'{n}_shortfall_equal_use']:.3f}")  # fmt: skip
    print(f"{len(keys)} lives in {time.time() - started:.0f} s -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
