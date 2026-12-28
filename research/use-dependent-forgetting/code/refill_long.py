"""Observation, not a claim: does the refill rule of experiment 5 hold beyond ten minutes?

    python research/use-dependent-forgetting/code/refill_long.py --out research/use-dependent-forgetting/results/refill_long

The often/rare lives of refill.py on wirings 71-78, two seeds not used there, for thirty
minutes. Writes every life to raw_rows.jsonl.gz, and to summary.json, per arm and time, the mean over
wirings and the worst wiring, with the settings and the commit. ``--check`` recalculates the
summary from the raw rows. About five minutes on four cores.
"""  # noqa: E501

from __future__ import annotations

import argparse
import gzip
import json
import subprocess
import sys
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from input_use import GAIN  # noqa: E402
from life import ROOT, life, place_edges, side_edges  # noqa: E402
from refill import ARMS, R  # noqa: E402
from rule import UsePlasticity, UseRule  # noqa: E402
from wirings import NEW  # noqa: E402

CHECKS = (180_000, 600_000, 1_200_000, 1_800_000)
WIRINGS, SEEDS, SIDES = tuple(range(71, 79)), (1400, 1401), ("left", "right")
ARMS_LONG = ("off", NEW, R)


def one(key: tuple[str, int, int, str]) -> dict[str, Any]:
    arm, topology, seed, side = key
    rule = ARMS[arm]
    r = life(seed, side, lambda: None if rule is None else UsePlasticity(UseRule(**rule)),
             n=20, gain=GAIN, checks=CHECKS, topology=topology)  # fmt: skip
    often, rare = side_edges(side, GAIN, topology)
    w = [r[f"w_{ms}"] for ms in CHECKS]
    return {
        **dict(zip(("arm", "topology", "seed", "history"), key, strict=True)),
        "rates_hz": [round(x, 5) for x in r["rates_hz"]],
        "often": [round(float(x[often].mean()), 5) for x in w],
        "rare": [round(float(x[rare].mean()), 5) for x in w],
        "peak_rate": round(r["peak_rate"], 4),
    }


def summary(rows: list[dict[str, Any]]) -> dict[str, list[float]]:
    at = {(r["arm"], r["topology"], r["seed"], r["history"]): r for r in rows}

    def grid(arm: str, name: str) -> np.ndarray:  # wiring x life x time
        return np.array([[at[arm, t, s, h][name] for s in SEEDS for h in SIDES] for t in WIRINGS])

    out: dict[str, list[float]] = {}
    for arm in ARMS_LONG[1:]:
        rate = (grid(arm, "rates_hz") / grid("off", "rates_hz")).mean(axis=1)
        gap = (grid(arm, "often") - grid(arm, "rare")).mean(axis=1)
        for name, v in (("rate_part", rate), ("weight_gap", gap)):
            out[f"{name}_{arm}"] = v.mean(axis=0).round(3).tolist()
            out[f"{name}_{arm}_worst"] = v.min(axis=0).round(3).tolist()
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    raw = args.out / "raw_rows.jsonl.gz"
    if args.check:
        with gzip.open(raw, "rt") as f:
            got = summary([json.loads(line) for line in f])
        want = json.loads((args.out / "summary.json").read_text(encoding="utf-8"))["summary"]
        print("same" if got == want else "different")
        return int(got != want)
    keys = [(a, t, s, h) for t in WIRINGS for s in SEEDS for h in SIDES for a in ARMS_LONG]
    place_edges("left", GAIN)  # compiles fast.c once, before the workers start
    git = ["git", "rev-parse", "--short", "HEAD"]
    head = subprocess.run(git, cwd=ROOT, capture_output=True, text=True).stdout.strip()
    with Pool(args.jobs) as pool:
        rows = pool.map(one, keys, chunksize=len(ARMS_LONG) * 2)
    args.out.mkdir(parents=True, exist_ok=True)
    with gzip.GzipFile(raw, "wb", mtime=0) as f:
        for r in rows:
            f.write((json.dumps(r) + "\n").encode())
    record = {
        "command": "python research/use-dependent-forgetting/code/refill_long.py --out {out}",
        "commit": head or "unknown",
        "seeds": SEEDS,
        "config": {
            "topologies": WIRINGS,
            "histories": SIDES,
            "pokes": 20,
            "gain": GAIN,
            "checks_ms": CHECKS,
            "arms": {a: ARMS[a] for a in ARMS_LONG},
            "noise_seed": "5000 + seed",
        },
        "summary": summary(rows),
    }
    (args.out / "summary.json").write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(record["summary"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
