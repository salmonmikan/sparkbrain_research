"""spark-differentiation, experiment 16: how fast the use counts should fade.

    python code/exp16.py --out results/exp16        (from research/spark-differentiation)

Experiment 15 had one speed (a time constant of 3 minutes): the third generation came to be used
and the trace of the first experience got thinner. The same lives with a slower speed (10 minutes),
beside that speed and the field whose counts never fade. Is the third still used while more of the
first trace stays? The lives, the groups and what is measured are those of
experiment 15. Plan and lines: ../notes/exp16_plan_20261231.md.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import exp15  # noqa: E402
from exp15 import Raw  # noqa: E402
from run import ROOT, shown  # noqa: E402

RULES = {"keep": np.inf, "fade3": 3.0, "fade10": 10.0}


def one_seed(job: tuple[int, int]) -> Raw:
    exp15.RULES = RULES
    return exp15.one_seed(job)


def measures(raw: Raw, idx: np.ndarray) -> dict[str, np.ndarray]:
    exp15.RULES = RULES
    out = exp15.measures(raw, idx)
    for k in [k.removesuffix("_keep") for k in out if k.endswith("_keep") and "minus" not in k]:
        out[f"{k}_fade10_minus_fade3"] = out[f"{k}_fade10"] - out[f"{k}_fade3"]
    return out


def lines(m: dict[str, float]) -> dict[str, bool]:
    """The lines of the plan, fixed before the run."""
    out = {}
    for rule in RULES:
        if rule == "keep":
            continue
        out[f"U_{rule}_the_third_is_used"] = m[f"whole_third_{rule}_low"] > 0
        out[f"M_{rule}_more_than_without"] = m[f"whole_third_{rule}_minus_keep_low"] > 0
        out[f"G3_{rule}_the_third_stay"] = m[f"part3_third_{rule}_low"] > 0
    out["K_more_of_the_first_stays"] = m["trace1_fade10_minus_fade3_low"] > 0
    out["C1_fade3_the_first_part_is_lost_more"] = m["trace1_fade3_minus_keep_high"] < 0
    out["C2_fade3_the_elder_let_go"] = m["part1_elder_fade3_minus_keep_high"] < 0
    return out


def numbers(raw: Raw) -> tuple[list[dict[str, float]], dict[str, float]]:
    n = len(raw["cut_elder_keep"])
    idx = np.random.default_rng(16).integers(0, n, (4000, n))
    idx = np.concatenate([np.arange(n)[None], idx])
    m: dict[str, float] = {}
    for k, v in measures(raw, idx).items():
        low, high = np.quantile(v[1:], [0.025, 0.975])
        m[k], m[f"{k}_low"], m[f"{k}_high"] = float(v[0]), float(low), float(high)
    each = measures(raw, np.arange(n)[:, None])
    for rule in RULES:
        m[f"field_rate_{rule}"] = float(raw[f"meta_{rule}"][..., 0].mean())
        m[f"field_peak_{rule}"] = float(raw[f"meta_{rule}"][..., 1].max())
        m[f"use_{rule}"] = float(raw[f"use_{rule}"].mean())
        if rule != "keep":
            for k in ("whole_third", "out_third", "trace1"):
                m[f"wirings_{k}_{rule}"] = float((each[f"{k}_{rule}_minus_keep"] > 0).sum())
    m |= {f"line_{k}": float(v) for k, v in lines(m).items()}
    kept = [k for k in each if "_minus_" not in k and k.split("_")[0] != "answer"]
    return [{k: round(float(each[k][t]), 6) for k in kept} for t in range(n)], m


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--wirings", type=int, nargs="+", default=list(range(2901, 2949)))
    ap.add_argument("--seeds", type=int, nargs="+", default=[87_100, 87_101, 87_102])
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--check", action="store_true", help="recalculate from the raw file")
    args = ap.parse_args()
    path = args.out / "raw.npz"
    if args.check:
        _, m = numbers({k: v.astype(float) for k, v in np.load(path).items()})
        old = json.loads((args.out / "result.json").read_text())["metrics"]
        bad = [k for k in m if not np.isclose(m[k], old[k], atol=1e-6, equal_nan=True)]
        print(f"{len(m)} numbers, {len(bad)} differ", bad[:5])
        raise SystemExit(bool(bad))
    start = time.time()
    args.out.mkdir(parents=True, exist_ok=True)
    rows = []
    with Pool(args.workers) as pool:
        jobs = [(t, s) for t in args.wirings for s in args.seeds]
        for i, part in enumerate(pool.imap(one_seed, jobs), 1):
            rows.append(part)
            print(i, "of", len(jobs), round(time.time() - start), "s", flush=True)
    shape = (len(args.wirings), len(args.seeds))
    raw = {k: np.array([r[k] for r in rows]) for k in rows[0]}
    raw = {k: v.reshape(*shape, *v.shape[1:]) for k, v in raw.items()}
    np.savez_compressed(path, **raw)
    values, m = numbers({k: v.astype(float) for k, v in np.load(path).items()})
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    result = {
        "schema": "sparkbrain-result/1", "theme": "spark-differentiation", "agent": "claude-duet",
        "command": "python research/spark-differentiation/code/exp16.py " + " ".join(sys.argv[1:]),
        "commit": commit.stdout.strip(), "seeds": args.seeds, "wirings": args.wirings,
        "date": dt.datetime.now(dt.UTC).strftime("%Y-%m-%d"),
        "seconds": round(time.time() - start), "metrics": m,
        "per_wiring": dict(zip(map(str, args.wirings), values, strict=True)), "raw": [shown(path)],
    }  # fmt: skip
    (args.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
