"""Looked at after experiment 6: how often are each place's own connections used while it is poked?

    python research/use-dependent-forgetting/code/place_use.py --out research/use-dependent-forgetting/results/place_use

In larger and in sparser fields the often/rare difference came out smaller. This counts, during
the 18 + 2 pokes only, how often the two ends of each connection fired together, for the
wirings of both runs of experiment 6 (one seed each), and sets it beside the difference
measured there. An observation, not a claim. About forty seconds on one core.
"""  # noqa: E501

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from life import life, side_edges  # noqa: E402
from other_fields import ARMS, GAIN, SHAPES, SIDES  # noqa: E402
from refill import R  # noqa: E402
from rule import UsePlasticity, UseRule  # noqa: E402

RUNS = ("exp6", "exp6_wirings200")


def use(name: str, topology: int, seed: int) -> tuple[float, float]:
    """Mean co-firings of a connection of the often and of the rarely poked place."""
    shape, both = SHAPES[name], []
    for history in SIDES:
        r = life(seed, history, lambda: UsePlasticity(UseRule(**ARMS[R])), n=20, gain=GAIN,
                 checks=(100,), topology=topology, shape=shape)  # fmt: skip
        sides = side_edges(history, GAIN, topology, shape)
        both.append([float(r["use_train"][side].mean()) for side in sides])
    often, rare = np.mean(both, axis=0)
    return float(often), float(rare)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    rows = []
    for run in RUNS:
        folder = HERE.parent / "results" / run
        config = json.loads((folder / "result.json").read_text(encoding="utf-8"))
        table = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
        for name, topologies in config["config"]["topologies"].items():
            for t in topologies:
                often, rare = use(name, t, config["seeds"][0])
                gap = table[name][f"t{t}"]["weight_gap_600000"]
                rows.append({"run": run, "shape": name, "topology": t, "often_use": round(often, 3),
                             "rare_use": round(rare, 3), "weight_gap": gap})  # fmt: skip
    means = {
        n: {k: round(float(np.mean([r[k] for r in rows if r["shape"] == n])), 3)
            for k in ("often_use", "rare_use", "weight_gap")} for n in SHAPES
    }  # fmt: skip

    def r_with_gap(value: np.ndarray, pick: np.ndarray) -> float:
        gap = np.array([r["weight_gap"] for r in rows])
        return round(float(np.corrcoef(value[pick], gap[pick])[0, 1]), 3)

    often, rare = (np.array([r[k] for r in rows]) for k in ("often_use", "rare_use"))
    pairs = {"often_use": often, "often_minus_rare": often - rare}
    correlation = {
        f"{what}_{run}": r_with_gap(v, np.array([r["run"] == run for r in rows]))
        for what, v in pairs.items() for run in RUNS
    }  # fmt: skip
    args.out.mkdir(parents=True, exist_ok=True)
    out = {"by_shape": means, "correlation_with_weight_gap": correlation, "wirings": rows}
    (args.out / "summary.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    for n, m in means.items():
        print(n, m)
    print(correlation)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
