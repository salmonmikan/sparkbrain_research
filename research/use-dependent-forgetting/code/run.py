"""use-dependent-forgetting, experiment 1: used connections stay, unused ones fade, and the
field never stops running or learning. What is left of what it was given?

    python research/use-dependent-forgetting/code/run.py --out research/use-dependent-forgetting/results/exp1

Plan, arms and what each number means: ../notes/exp1_plan_20261225.md. Needs NumPy and a C
compiler (fast.c is the runtime's field in C; test_rule.py checks it is spike-for-spike the
same). About six minutes on four cores. ``--quick`` is a smoke test.
"""  # noqa: E501

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import math
import subprocess
import sys
import time
from collections.abc import Callable
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from life import (  # noqa: E402
    CHECK_MS,
    OTHER,
    PLACES,
    ROOT,
    cos_matrix,
    life,
    pair_scores,
    place_edges,
)
from rule import UsePlasticity, UseRule  # noqa: E402

from sparkbrain.runtime import CoFiringPlasticity  # noqa: E402

THEME = "use-dependent-forgetting"
COMMAND = "python research/use-dependent-forgetting/code/run.py --out {out}"

RULES: dict[str, dict[str, float]] = {
    "use": {},
    "flat": {"hold": 0.0},
    "use_idle10": {"idle": 0.1},
    "use_idle03": {"idle": 0.03},
    "flat_idle03": {"idle": 0.03, "hold": 0.0},
    "flat20_idle03": {"idle": 0.03, "hold": 0.0, "tau_ms": 20_000.0},
}
ARMS = ("off", "cofire", "cofire_input", *RULES)
ARMS_G35 = ("off", "use", "use_idle03")
HISTORIES = {"n1": ("forward", "backward", 1), "n20": ("forward", "backward", 20),
             "freq": ("left", "right", 20)}  # fmt: skip
FADED = 0.1  # a connection below a tenth of its starting weight counts as gone
STEP = 200  # the wiring is written down in steps of 1/200 of the starting weight
WIRING = ("w_before", "w_0", *(f"w_{ms}" for ms in CHECK_MS))
RUNAWAY_HZ = 50.0  # reverberation's line (0.5 spikes per unit per 10 ms), over the last second


def make(arm: str) -> Callable[[], Any]:
    if arm == "off":
        return lambda: None
    if arm.startswith("cofire"):
        return lambda: CoFiringPlasticity(gate="input" if arm == "cofire_input" else "on")
    return lambda: UsePlasticity(UseRule(**RULES[arm]))


def job(key: tuple[float, str, str, int, str]) -> tuple[Any, dict[str, Any]]:
    gain, arm, kind, seed, history = key
    return key, life(seed, history, make(arm), n=HISTORIES[kind][2], gain=gain)


def boot_ci(scores: np.ndarray, rng: np.random.Generator, reps: int = 1000) -> list[float]:
    """95% interval of a pair accuracy when the *seeds* are resampled."""
    n = len(scores)
    means = []
    for _ in range(reps):
        pick = rng.integers(0, n, n)
        table = scores[np.ix_(pick, pick)]  # a seed never meets itself: nan
        if np.isfinite(table).any():
            means.append(np.nanmean(table))
    return [round(float(q), 4) for q in np.quantile(means, [0.025, 0.975])]


def null95(a: np.ndarray, b: np.ndarray, rng: np.random.Generator, reps: int = 200) -> float:
    """95% point of the pair accuracy when each seed's two labels are swapped at random."""
    n = len(a)
    d = cos_matrix(np.vstack([a, b]))
    vals = []
    for _ in range(reps):
        swap = rng.random(n) < 0.5
        ia = np.where(swap, np.arange(n) + n, np.arange(n))
        ib = np.where(swap, np.arange(n), np.arange(n) + n)
        s = 0.0
        for x, y in ((ia, ib), (ib, ia)):
            diff = d[np.ix_(x, y)] - d[np.ix_(x, x)]
            t = np.where(np.abs(diff) < 1e-12, 0.5, (diff > 0).astype(float))
            s += (t.sum() - np.trace(t)) / (n * (n - 1))
        vals.append(s / 2)
    return round(float(np.quantile(vals, 0.95)), 4)


def summarize(runs: dict[Any, dict[str, Any]], seeds: list[int]) -> dict[str, Any]:
    cells: dict[str, Any] = {}
    for gain, arm, kind in sorted({k[:3] for k in runs}):
        rng = np.random.default_rng(1)
        ha, hb, _ = HISTORIES[kind]
        rows = [runs[gain, arm, kind, s, h] for s in seeds for h in (ha, hb)]

        def grid(name: str, h: str, minus: bool = False) -> np.ndarray:
            got = [runs[gain, arm, kind, s, h] for s in seeds]  # noqa: B023
            return np.array([r[name] - (r["w_before"] if minus else 0) for r in got], float)

        cell: dict[str, Any] = {"gain": gain, "arm": arm, "kind": kind, "n_seeds": len(seeds)}
        decode: dict[str, Any] = {}
        for ms in CHECK_MS:
            if kind == "freq":
                resp = [np.hstack([grid(f"resp_{p}_{ms}", h) for p in PLACES]) for h in (ha, hb)]
                views = {"resp": resp}
            else:
                views = {v: [grid(f"{v}_{ms}", h) for h in (ha, hb)] for v in ("center", "bwd")}
            views["wiring"] = [grid(f"w_{ms}", h, minus=True) for h in (ha, hb)]
            for view, (a, b) in views.items():
                s = pair_scores(a, b)
                decode[f"{view}_{ms}"] = {
                    "accuracy": round(float(np.nanmean(s)), 4),
                    "ci95": boot_ci(s, rng),
                    "null95": null95(a, b, rng),
                }
        cell["decode"] = decode
        end = f"w_{CHECK_MS[-1]}"
        top, low = [], []
        for r in rows:
            q = np.quantile(r["use_train"], [0.2, 0.8])
            top.append(r[end][r["use_train"] >= q[1]])
            low.append(r[end][r["use_train"] <= q[0]])
        cell["most_used_weight"] = float(np.mean([w.mean() for w in top]))
        cell["least_used_weight"] = float(np.mean([w.mean() for w in low]))
        cell["most_used_gone"] = float(np.mean([(w < FADED).mean() for w in top]))
        cell["least_used_gone"] = float(np.mean([(w < FADED).mean() for w in low]))
        cell["gone"] = float(np.mean([(r[end] < FADED).mean() for r in rows]))
        cell["rates_hz"] = np.mean([r["rates_hz"] for r in rows], axis=0).round(3).tolist()
        cell["last_rate_hz"] = float(np.mean([r["last_rate_hz"] for r in rows]))
        cell["runaway"] = int(sum(r["last_rate_hz"] >= RUNAWAY_HZ for r in rows))
        cell["peak_rate"] = float(max(r["peak_rate"] for r in rows))
        if kind == "freq":
            for ms in (0, *CHECK_MS):
                per_seed = []
                for s in seeds:
                    pair = []
                    for h in (ha, hb):
                        r = runs[gain, arm, kind, s, h]
                        both = r["edges_left"] & r["edges_right"]
                        w = r[f"w_{ms}"]
                        often, rare = (w[r[f"edges_{p}"] & ~both] for p in (h, OTHER[h]))
                        row = [often.mean(), rare.mean(),
                               (often < FADED).mean(), (rare < FADED).mean()]  # fmt: skip
                        if ms:
                            row += [r[f"resp_{h}_{ms}"].sum(), r[f"resp_{OTHER[h]}_{ms}"].sum()]
                        pair.append(row)
                    per_seed.append(np.mean(pair, axis=0))  # both places take each role once
                t = np.array(per_seed)
                names = ("often_weight", "rare_weight", "often_gone", "rare_gone",
                         "often_spikes", "rare_spikes")  # fmt: skip
                got = {k: round(float(v), 4) for k, v in zip(names, t.mean(axis=0), strict=False)}
                for name, col in (("weight_gap", 0), ("spikes_gap", 4)):
                    if col + 1 < t.shape[1]:
                        gap = t[:, col] - t[:, col + 1]
                        idx = rng.integers(0, len(gap), (2000, len(gap)))
                        ci = np.quantile(gap[idx].mean(axis=1), [0.025, 0.975])
                        got[name] = round(float(gap.mean()), 4)
                        got[f"{name}_ci95"] = [round(float(q), 4) for q in ci]
                cell[f"places_{ms}"] = got
        cells[f"g{gain}|{arm}|{kind}"] = cell
    return cells


def metrics_from(cells: dict[str, Any]) -> dict[str, float]:
    """Flat names: <what>_<arm>_<kind>[_<check>], "_g35" added for gain 3.5."""
    m: dict[str, float] = {}
    for c in cells.values():
        tag, sfx = f"{c['arm']}_{c['kind']}", "" if c["gain"] == 3.0 else "_g35"
        for k, d in c["decode"].items():
            view, ms = k.rsplit("_", 1)
            m[f"decode_{view}_{tag}_{ms}{sfx}"] = d["accuracy"]
        for k in ("most_used_weight", "least_used_weight", "most_used_gone", "least_used_gone",
                  "gone", "last_rate_hz", "runaway", "peak_rate"):  # fmt: skip
            m[f"{k}_{tag}{sfx}"] = c[k]
        for ms in (0, *CHECK_MS):
            for k, v in c.get(f"places_{ms}", {}).items():
                if not isinstance(v, list):
                    m[f"{k}_{tag}_{ms}{sfx}"] = v
        for k in ("runaway",):
            m[f"{k}_all_{c['arm']}"] = m.get(f"{k}_all_{c['arm']}", 0.0) + c[k]
    return {k: round(float(v), 4) for k, v in sorted(m.items()) if math.isfinite(v)}


def read_out(run: dict[str, Any]) -> dict[str, Any]:
    """The wiring as it is written down: steps of 1/STEP, rounded down.

    Every number in result.json is computed from these steps, never from the full-precision
    weights, so ``--check`` gets the very same numbers back from the raw files. Rounding
    down keeps "below FADED" exact.
    """
    out = dict(run)
    for k in WIRING:
        out[k] = np.minimum(np.floor(run[k] * STEP + 1e-9), 65_535).astype(np.uint16) / STEP
    out["use_train"] = np.asarray(run["use_train"]).astype(np.int64)
    return out


def write_raw(out: Path, runs: dict[Any, dict[str, Any]]) -> list[Path]:
    """One line per life, plus the wiring at the start and at every check in an npz.

    To keep the file small each check holds the change in steps since the one before
    (uint16, wrapping), as two planes of bytes: high, then low. ``load_raw`` undoes it.
    """
    order = sorted(runs)
    with gzip.GzipFile(out / "raw_rows.jsonl.gz", "wb", mtime=0) as f:
        for key in order:
            r = runs[key]
            row: dict[str, Any] = {"gain": key[0], "arm": key[1], "kind": key[2]}
            for k, v in r.items():
                if isinstance(v, np.ndarray):
                    if k.startswith(("center", "bwd", "resp")):
                        row[k] = v.astype(int).tolist()
                else:
                    row[k] = v
            f.write((json.dumps(row) + "\n").encode())
    packed: dict[str, np.ndarray] = {}
    last = np.uint16(0)
    for k in WIRING:
        steps = np.rint(np.array([runs[key][k] for key in order]) * STEP).astype(np.uint16)
        change = steps - last
        packed[k] = np.stack([change >> 8, change & 255]).astype(np.uint8)
        last = steps
    packed["use_train"] = np.array([runs[key]["use_train"] for key in order]).astype(np.uint32)
    for gain in sorted({key[0] for key in order}):
        for place in PLACES:
            packed[f"edges_{place}_g{gain}"] = place_edges(place, gain)
    np.savez_compressed(out / "raw_wiring.npz", **packed)
    return [out / "raw_rows.jsonl.gz", out / "raw_wiring.npz"]


def load_raw(out: Path) -> dict[Any, dict[str, Any]]:
    """The runs back from the two raw files, enough for ``summarize``."""
    z = np.load(out / "raw_wiring.npz")
    wiring = {"use_train": z["use_train"].astype(np.int64)}
    steps = np.uint16(0)
    for k in WIRING:
        high, low = z[k].astype(np.uint16)
        steps = steps + (high << 8 | low)
        wiring[k] = steps / STEP
    runs = {}
    with gzip.open(out / "raw_rows.jsonl.gz", "rt") as f:
        for i, line in enumerate(f):
            row = json.loads(line)
            r = {k: np.array(v) if k.startswith(("center", "bwd", "resp")) else v
                 for k, v in row.items()}  # fmt: skip
            r |= {k: v[i] for k, v in wiring.items()}
            r |= {f"edges_{p}": z[f"edges_{p}_g{row['gain']}"] for p in PLACES}
            runs[row["gain"], row["arm"], row["kind"], row["seed"], row["history"]] = r
    return runs


def check(out: Path) -> int:
    """Recalculate every metric from the raw files alone and compare with result.json."""
    want = json.loads((out / "result.json").read_text(encoding="utf-8"))
    got = metrics_from(summarize(load_raw(out), want["seeds"]))
    off = {k: (v, got.get(k)) for k, v in want["metrics"].items() if got.get(k) != v}
    for k, pair in off.items():
        print(k, *pair)
    print(f"{len(want['metrics']) - len(off)} of {len(want['metrics'])} metrics recalculated")
    return int(bool(off) or got.keys() != want["metrics"].keys())


def _rel(p: Path) -> str:
    p = p.resolve()
    return str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--check", action="store_true", help="recalculate --out from its raw files")
    parser.add_argument("--first-seed", type=int, default=100)
    parser.add_argument("--seeds", type=int, default=48)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--quick", action="store_true", help="3 seeds, gain 3.0 only")
    args = parser.parse_args(argv)
    if args.check:
        return check(args.out)
    args.out.mkdir(parents=True, exist_ok=True)
    seeds = list(range(args.first_seed, args.first_seed + (3 if args.quick else args.seeds)))
    plan = [(3.0, a) for a in ARMS] + ([] if args.quick else [(3.5, a) for a in ARMS_G35])
    keys = [(g, a, k, s, h) for g, a in plan for k, (x, y, _) in HISTORIES.items()
            for s in seeds for h in (x, y)]  # fmt: skip
    place_edges("left", 3.0)  # compiles fast.c once, before the workers start
    started = time.time()
    with Pool(args.jobs) as pool:
        runs = {k: read_out(r) for k, r in pool.imap_unordered(job, keys, chunksize=4)}
    cells = summarize(runs, seeds)
    raw = write_raw(args.out, runs)
    (args.out / "summary.json").write_text(json.dumps(cells, indent=1) + "\n", encoding="utf-8")
    head = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True
    )
    config = {
        "arms": {a: RULES.get(a, {}) for a in ARMS},
        "arms_gain_3.5": list(ARMS_G35),
        "rule_defaults": {k: (None if v == math.inf else v) for k, v in vars(UseRule()).items()},
        "checks_ms": list(CHECK_MS),
        "lives": len(keys),
        "noise_seed": "5000 + seed",
        "wiring_order": "connections sorted by (source, target); raw_wiring.npz rows sorted by "
        "(gain, arm, kind, seed, history), like raw_rows.jsonl.gz",
        "wiring_step": f"1/{STEP} of the starting weight, rounded down",
    }
    record = {
        "schema": "sparkbrain-result/1",
        "theme": THEME,
        "agent": "claude-duet",
        "command": COMMAND,
        "commit": head.stdout.strip() or "unknown",
        "seeds": seeds,
        "config": config,
        "metrics": metrics_from(cells),
        "raw": [_rel(p) for p in raw],
        "created": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
    }
    text = json.dumps(record, indent=2, ensure_ascii=False)
    (args.out / "result.json").write_text(text + "\n", encoding="utf-8")
    print(f"{len(keys)} lives in {time.time() - started:.0f} s -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
