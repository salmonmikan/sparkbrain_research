"""Experiment 10, counted after the fact: which wirings lose the scene, and their seats."""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import numpy as np
from unsaid import quantities

RESULTS = Path(__file__).resolve().parents[1] / "results"


def main() -> None:
    found: dict[int, dict[str, float]] = {}
    for block in ("exp10_a", "exp10_b"):
        with gzip.open(RESULTS / block / "raw.jsonl.gz", "rt", encoding="utf-8") as lines:
            for line in lines:
                row = json.loads(line)
                if row["arm"] == "found":
                    found[row["seed"]] = quantities(row)
    of = {key: np.array([q[key] for q in found.values()]) for key in next(iter(found.values()))}
    mixed, short = of["mixed"] > 0, of["short"] > 0
    groups = {
        "all": np.ones(len(found), bool),
        "mixed": mixed,
        "not mixed": ~mixed,
        "short, not mixed": short & ~mixed,
        "neither": ~short & ~mixed,
    }
    for name, who in groups.items():
        means = {
            k: round(float(of[k][who].mean()), 3) for k in ("turn_4", "stay_5", "turn_first_5")
        }
        print(name, int(who.sum()), means)
    total, odd, bad = (int(of[k].sum()) for k in ("seats", "mixed", "short"))
    print(f"seats {total}: mixed {odd}, not all three pairs {bad - odd}")
    lost = {seed for seed, q in found.items() if q["stay_5"] < 0.9}
    print("stay_5 < .90:", sorted(lost))
    print("of them with a mixed seat:", sum(found[seed]["mixed"] > 0 for seed in lost))


if __name__ == "__main__":
    main()
