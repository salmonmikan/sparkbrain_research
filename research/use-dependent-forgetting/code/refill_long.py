"""Observation, not a claim: does the refill rule of experiment 5 hold beyond ten minutes?

    python research/use-dependent-forgetting/code/refill_long.py --out research/use-dependent-forgetting/results/refill_long

The often/rare lives of refill.py on wirings 71-78, two seeds not used there, for thirty
minutes. Writes one summary.json: per arm and time, the mean over wirings and the worst wiring.
About five minutes on four cores.
"""  # noqa: E501

from __future__ import annotations

import argparse
import json
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from input_use import GAIN  # noqa: E402
from life import life, place_edges, side_edges  # noqa: E402
from refill import ARMS, R  # noqa: E402
from rule import UsePlasticity, UseRule  # noqa: E402
from wirings import NEW  # noqa: E402

CHECKS = (180_000, 600_000, 1_200_000, 1_800_000)
WIRINGS, SEEDS, SIDES = tuple(range(71, 79)), (1400, 1401), ("left", "right")


def one(key: tuple[str, int, int, str]) -> np.ndarray:
    arm, topology, seed, side = key
    rule = ARMS[arm]
    r = life(seed, side, lambda: None if rule is None else UsePlasticity(UseRule(**rule)),
             n=20, gain=GAIN, checks=CHECKS, topology=topology)  # fmt: skip
    often, rare = side_edges(side, GAIN, topology)
    w = [r[f"w_{ms}"] for ms in CHECKS]
    return np.array([r["rates_hz"], [x[often].mean() for x in w], [x[rare].mean() for x in w]])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    arms = ("off", NEW, R)
    keys = [(a, t, s, h) for t in WIRINGS for s in SEEDS for h in SIDES for a in arms]
    place_edges("left", GAIN)  # compiles fast.c once, before the workers start
    with Pool(args.jobs) as pool:
        got = np.array(pool.map(one, keys, chunksize=len(arms) * 2))
    # wiring x life x arm x (rate, often, rare) x time
    got = got.reshape(len(WIRINGS), -1, len(arms), 3, len(CHECKS))
    out: dict[str, object] = {"checks_ms": CHECKS, "topologies": WIRINGS, "seeds": SEEDS}
    for i, arm in enumerate(arms[1:], start=1):
        rate = (got[:, :, i, 0] / got[:, :, 0, 0]).mean(axis=1)
        gap = (got[:, :, i, 1] - got[:, :, i, 2]).mean(axis=1)
        for name, v in (("rate_part", rate), ("weight_gap", gap)):
            out[f"{name}_{arm}"] = v.mean(axis=0).round(3).tolist()
            out[f"{name}_{arm}_worst"] = v.min(axis=0).round(3).tolist()
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "summary.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
