#!/usr/bin/env python3
"""Looked at after the run of exp9; no lines were set for these.

python research/link-seats/code/after9.py DIR    # DIR/raw.npz of aside.py -> a table

``room`` takes in less of the first order, so it has less to lose. The loss is read again as a
share of what was there (ratio of means, wirings drawn anew 10,000 times), and at the same size of
what was there (the loss fitted on it, both arms together).
"""

from __future__ import annotations

import sys
from pathlib import Path

import aside  # puts the other themes' code on the path
import numpy as np


def main(out: Path) -> None:
    with np.load(out / "raw.npz") as z:
        looks, orders = z["looks"], z["orders"]
    at = [
        [
            np.array(
                [aside.lead(m, o) for m, o in zip(looks[:, a, 1, k], orders[:, 0], strict=True)]
            )
            for k in (0, 1)
        ]
        for a in (0, 1)
    ]
    rng = np.random.default_rng(0)
    draws = rng.integers(0, len(orders), (10_000, len(orders)))

    def kept(a: int, d: np.ndarray) -> np.ndarray:
        return at[a][1][d].mean(-1) / at[a][0][d].mean(-1)

    def slope(d: np.ndarray) -> float:
        """The loss that room spares when what was there is the same."""
        there = np.concatenate([at[0][0][d], at[1][0][d]])
        lost = there - np.concatenate([at[0][1][d], at[1][1][d]])
        room = np.repeat([0.0, 1.0], len(d))
        return -float(
            np.linalg.lstsq(np.stack([np.ones_like(there), there, room], 1), lost, None)[0][2]
        )

    everyone = np.arange(len(orders))
    for name, value, many in (
        ("share left, plain", kept(0, everyone), kept(0, draws)),
        ("share left, room", kept(1, everyone), kept(1, draws)),
        ("room - plain", kept(1, everyone) - kept(0, everyone), kept(1, draws) - kept(0, draws)),
        ("loss spared at the same start", slope(everyone), [slope(d) for d in draws[:4000]]),
    ):
        low, high = np.percentile(many, (0.5, 99.5))
        print(f"{name:32s}{value:8.3f}  99% [{low:.3f}, {high:.3f}]")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
