"""use-dependent-forgetting, experiment 3b: the often/rare difference ten minutes on.

    python research/use-dependent-forgetting/code/long_gap.py --out research/use-dependent-forgetting/results/exp3b

The left/right history of experiment 3 (18 pokes against 2) with ten minutes without input
instead of three, a few arms only. Plan and lines: ../notes/exp3b_plan_20261228.md. About six
minutes on four cores. ``--check`` recalculates every number from raw_rows.jsonl.gz (one line
per life: mean weight of the often and of the rare side at each check, firing in between).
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

from input_use import ARMS, GAIN, GAP_LINE, RATE_LINE  # noqa: E402
from life import ROOT, life, place_edges, side_edges  # noqa: E402
from rule import UsePlasticity, UseRule  # noqa: E402
from run import _rel  # noqa: E402

WATCH = ("off", "old_i03_t20", "old_i01_t15", "new_i01_t20", "none_t40")
NEW, OLD = "new_i01_t20", "old_i01_t15"  # about the same firing at three minutes
CHECKS = (60_000, 180_000, 300_000, 600_000)
SIDES = ("left", "right")


def job(key: tuple[str, int, str]) -> dict[str, Any]:
    arm, seed, history = key
    rule = ARMS[arm]
    r = life(seed, history, lambda: None if rule is None else UsePlasticity(UseRule(**rule)),
             n=20, gain=GAIN, checks=CHECKS)  # fmt: skip
    row: dict[str, Any] = {"arm": arm, "seed": seed, "history": history}
    row["rates_hz"] = [round(x, 5) for x in r["rates_hz"]]
    for name, side in zip(("often", "rare"), side_edges(history, GAIN), strict=True):
        row[name] = [round(float(r[f"w_{ms}"][side].mean()), 5) for ms in CHECKS]
    return row


def metrics_from(rows: list[dict[str, Any]], seeds: list[int]) -> dict[str, float]:
    """Means over seeds (the two mirrored histories averaged first) and 95% intervals."""
    at = {(r["arm"], r["seed"], r["history"]): r for r in rows}
    idx = np.random.default_rng(5).integers(0, len(seeds), (2000, len(seeds)))
    m: dict[str, float] = {}

    def grid(arm: str, name: str) -> np.ndarray:  # history x seed x check
        return np.array([[at[arm, s, h][name] for s in seeds] for h in SIDES])

    def note(name: str, x: np.ndarray) -> None:
        low, high = np.quantile(x[idx].mean(axis=1), [0.025, 0.975])
        m[name], m[f"{name}_low"], m[f"{name}_high"] = float(x.mean()), float(low), float(high)

    gap, rate = {}, {}
    for arm in WATCH:
        often, rare = grid(arm, "often"), grid(arm, "rare")
        gap[arm] = (often - rare).mean(axis=0)
        rate[arm] = (grid(arm, "rates_hz") / grid("off", "rates_hz")).mean(axis=0)
        for i, ms in enumerate(CHECKS):
            m[f"often_weight_{arm}_{ms}"] = float(often[..., i].mean())
            m[f"rare_weight_{arm}_{ms}"] = float(rare[..., i].mean())
            note(f"weight_gap_{arm}_{ms}", gap[arm][:, i])
            note(f"rate_part_{arm}_{ms}", rate[arm][:, i])
    for i, ms in enumerate(CHECKS):
        note(f"diff_gap_{NEW}_minus_{OLD}_{ms}", gap[NEW][:, i] - gap[OLD][:, i])
        note(f"diff_rate_{NEW}_minus_{OLD}_{ms}", rate[NEW][:, i] - rate[OLD][:, i])
    return {k: round(v, 4) for k, v in sorted(m.items())}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--check", action="store_true", help="recalculate --out from its raw file")
    parser.add_argument("--first-seed", type=int, default=800)
    parser.add_argument("--seeds", type=int, default=48)
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args(argv)
    raw = args.out / "raw_rows.jsonl.gz"
    if args.check:
        want = json.loads((args.out / "result.json").read_text(encoding="utf-8"))
        with gzip.open(raw, "rt") as f:
            got = metrics_from([json.loads(line) for line in f], want["seeds"])
        same = sum(got.get(k) == v for k, v in want["metrics"].items())
        print(f"{same} of {len(want['metrics'])} metrics recalculated")
        return int(got != want["metrics"])
    seeds = list(range(args.first_seed, args.first_seed + args.seeds))
    keys = [(a, s, h) for s in seeds for a in WATCH for h in SIDES]
    place_edges("left", GAIN)  # compiles fast.c once, before the workers start
    git = ["git", "rev-parse", "--short", "HEAD"]
    head = subprocess.run(git, cwd=ROOT, capture_output=True, text=True).stdout.strip()
    started = time.time()
    with Pool(args.jobs) as pool:
        rows = pool.map(job, keys, chunksize=len(WATCH) * 2)
    metrics = metrics_from(rows, seeds)
    args.out.mkdir(parents=True, exist_ok=True)
    with gzip.GzipFile(raw, "wb", mtime=0) as f:
        for r in rows:
            f.write((json.dumps(r) + "\n").encode())
    command = "python research/use-dependent-forgetting/code/long_gap.py --out {out}"
    record = {
        "schema": "sparkbrain-result/1",
        "theme": "use-dependent-forgetting",
        "agent": "claude-duet",
        "command": f"{command} --first-seed {args.first_seed} --seeds {args.seeds}",
        "commit": head or "unknown",
        "seeds": seeds,
        "config": {
            "arms": {a: ARMS[a] for a in WATCH},
            "gain": GAIN,
            "checks_ms": list(CHECKS),
            "lives": len(keys),
            "noise_seed": "5000 + seed",
            "lines": {"gap": GAP_LINE, "rate_part": RATE_LINE},
        },
        "metrics": metrics,
        "raw": [_rel(raw)],
        "created": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
    }
    text = json.dumps(record, indent=2, ensure_ascii=False)
    (args.out / "result.json").write_text(text + "\n", encoding="utf-8")
    for arm in WATCH:
        for k in ("weight_gap", "often_weight", "rare_weight", "rate_part"):
            print(f"{arm:12s} {k:12s}", *(f"{metrics[f'{k}_{arm}_{ms}']:.2f}" for ms in CHECKS))
    for k in ("gap", "rate"):
        name = f"diff_{k}_{NEW}_minus_{OLD}"
        print(name, *(f"{metrics[f'{name}_{ms}']:.3f} [{metrics[f'{name}_{ms}_low']:.3f}, "
                      f"{metrics[f'{name}_{ms}_high']:.3f}]" for ms in CHECKS))  # fmt: skip
    print(f"{len(keys)} lives in {time.time() - started:.0f} s -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
