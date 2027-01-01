"""A check added after experiment 4's run (no line): did the two-sided world H write a
different direction into the links of each side of the field?

Reads the fields saved by groups.py. Per field: (rightward - leftward link strength among inner
links whose both ends lie in columns 0-6) minus the same for columns 9-15. Under H the left
side is stroked rightward and the right side leftward, so H should lie above B and S.

    python research/outer-worlds/code/side_links.py --raw research/outer-worlds/results/exp4
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import groups  # noqa: E402
import pilot  # noqa: E402
from field import net  # noqa: E402

SIDES = ((0, 6), (9, 15))


def lean_of(w: Any, weights: np.ndarray, col: np.ndarray, inner: np.ndarray) -> float:
    """Left side minus right side, of (rightward - leftward link strength): each link's weight
    as a multiple of its weight at birth, among inner links with both ends on the side."""
    among = np.isin(w.src, inner) & np.isin(w.dst, inner) & (w.w > 0)
    step = col[w.dst] - col[w.src]
    gain = np.asarray(weights, dtype=float) / np.where(w.w > 0, w.w, 1.0)
    lean = []
    for lo, hi in SIDES:
        here = among & (col[w.src] >= lo) & (col[w.src] <= hi) & (col[w.dst] >= lo) & (
            col[w.dst] <= hi)  # fmt: skip
        lean.append(gain[here & (step > 0)].mean() - gain[here & (step < 0)].mean())
    return float(lean[0] - lean[1])


def side_lean(path: Path, seed: int) -> float:
    raw = np.load(path)
    return lean_of(net(seed), raw["w"], raw["xy"][:, 0], raw["inner"])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", required=True)
    ap.add_argument("--seeds", type=int, nargs=2, default=(17300, 17332))
    args = ap.parse_args()
    seeds, table = range(*args.seeds), {}
    for rule in groups.RULES:
        per = {wd: np.array([side_lean(Path(args.raw) / "raw" / f"{rule}_seed{s}_{wd}.npz", s)
                             for s in seeds]) for wd in "RLBHS"}  # fmt: skip
        for wd, v in per.items():
            table[f"{rule}__{wd}"] = [round(x, 4) for x in pilot.interval(v)]
        for other in "BS":
            gap = pilot.interval(per["H"] - per[other])
            table[f"{rule}__H_minus_{other}"] = [round(x, 4) for x in gap]
    out = {"what": "left side minus right side, of (rightward - leftward link strength)",
           "sides": SIDES, "seeds": [seeds.start, seeds.stop], "mean_low_high": table}
    (Path(args.raw) / "side_links.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(table, indent=1))


if __name__ == "__main__":
    main()
