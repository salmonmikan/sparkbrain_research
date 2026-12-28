"""Ten minutes without input: does the often/rare difference of experiment 3 stay? An
observation, not a claim (16 seeds).

    python research/use-dependent-forgetting/code/long_gap.py --out research/use-dependent-forgetting/results/long_gap

About four minutes on four cores.
"""  # noqa: E501

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from input_use import ARMS, GAIN  # noqa: E402
from life import ROOT, life, place_edges, side_edges  # noqa: E402
from rule import UsePlasticity, UseRule  # noqa: E402

WATCH = ("off", "old_i03_t20", "old_i01_t15", "new_i01_t20", "none_t40")
CHECKS = (60_000, 180_000, 300_000, 600_000)
SIDES = ("left", "right")


def job(key: tuple[str, int, str]) -> dict[str, Any]:
    arm, seed, history = key
    rule = ARMS[arm]
    r = life(seed, history, lambda: None if rule is None else UsePlasticity(UseRule(**rule)),
             n=20, gain=GAIN, checks=CHECKS)  # fmt: skip
    often, rare = side_edges(history, GAIN)
    return {
        "arm": arm, "seed": seed, "history": history,
        "rates_hz": [round(x, 4) for x in r["rates_hz"]],
        "often": [round(float(r[f"w_{ms}"][often].mean()), 4) for ms in CHECKS],
        "rare": [round(float(r[f"w_{ms}"][rare].mean()), 4) for ms in CHECKS],
    }  # fmt: skip


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--first-seed", type=int, default=700)
    parser.add_argument("--seeds", type=int, default=16)
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args(argv)
    seeds = range(args.first_seed, args.first_seed + args.seeds)
    keys = [(a, s, h) for s in seeds for a in WATCH for h in SIDES]
    place_edges("left", GAIN)  # compiles fast.c once
    git = ["git", "rev-parse", "--short", "HEAD"]
    head = subprocess.run(git, cwd=ROOT, capture_output=True, text=True).stdout.strip()
    with Pool(args.jobs) as pool:
        rows = pool.map(job, keys, chunksize=len(WATCH) * 2)
    means: dict[str, Any] = {}
    off = np.mean([r["rates_hz"] for r in rows if r["arm"] == "off"], axis=0)
    for arm in WATCH:
        mine = [r for r in rows if r["arm"] == arm]
        m = {k: np.mean([r[k] for r in mine], axis=0) for k in ("often", "rare", "rates_hz")}
        means[arm] = {
            "often": m["often"].round(3).tolist(), "rare": m["rare"].round(3).tolist(),
            "gap": (m["often"] - m["rare"]).round(3).tolist(),
            "rate_part": (m["rates_hz"] / off).round(3).tolist(),
        }  # fmt: skip
        print(arm, json.dumps(means[arm]))
    command = "python research/use-dependent-forgetting/code/long_gap.py --out {out}"
    record = {
        "agent": "claude-duet",
        "command": f"{command} --first-seed {args.first_seed} --seeds {args.seeds}",
        "commit": head or "unknown",
        "seeds": list(seeds),
        "config": {"arms": {a: ARMS[a] for a in WATCH}, "gain": GAIN, "checks_ms": list(CHECKS)},
        "means": means,
        "rows": rows,
    }
    args.out.mkdir(parents=True, exist_ok=True)
    text = json.dumps(record, ensure_ascii=False)
    (args.out / "result.json").write_text(text + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
