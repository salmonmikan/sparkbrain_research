"""Puts small tries 7 and 8 beside experiment 1, wiring by wiring (used wirings: clues, no lines).

    python research/linked-fields/code/beside.py DIR [DIR ...]   # results/exp1, results/pick7, ...

Only wirings that every DIR has are counted. ± is two standard errors over the wirings.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

import alone  # isort: skip  (puts the other themes' code on the path)
import chain
import exp1
import where

PAIRS = (
    ("foe4", "weak"),
    ("two/weak", "weak"),
    ("two/foe4", "two/weak"),
    ("two/foe4", "foe4"),
    ("two/link4", "two/weak"),
    ("two/link4", "two/linkodd4"),
    ("new/link4", "new/linkodd4"),
    ("new/link4", "weak"),
    ("side1", "weak"),
    ("side1", "foe4"),
    ("two/link1", "two/weak"),
    ("two/link1", "two/linkodd1"),
    ("new/link1", "new/linkodd1"),
    ("new/link1", "weak"),
)


def each(d: Path) -> dict[str, np.ndarray]:
    """Arm → right middle alone, both middles, lead (points) in one wiring."""
    with np.load(d / "raw.npz") as z:
        first, arms = z["first"], z["arms"].tolist() if "arms" in z else exp1.ARMS
    got = {}
    for i, a in enumerate(arms):
        x = np.array(
            [[alone.after(y, pair, "start") for y in first[i, k]]
             for k, pair in enumerate(chain.PAIRS)]
        )  # fmt: skip
        c, m = where.cases(x), x.mean((0, 1, 2, 3))
        got[a] = 100 * np.array([c["M_right"].mean(), c["M_both"].mean(), m[0] - m[1]])
    return got


def main(roots: list[Path]) -> None:
    has = [{d.parent.name for d in r.glob("topology*/raw.npz")} for r in roots]
    names = sorted(set.intersection(*has))
    got: dict[str, list[np.ndarray]] = {}
    for t in names:
        for r in roots:
            for a, x in each(r / t).items():
                got.setdefault(a, []).append(x)
    v = {a: np.array(x) for a, x in got.items()}
    print(len(names), "wirings\n\n| arm | M, right only | M, both | lead |\n|---|---|---|---|")
    for a, x in v.items():
        print(f"| {a} | " + " | ".join(f"{y:.1f}" for y in x.mean(0)) + " |")
    print("\n| difference | M, right only | M, both | lead |\n|---|---|---|---|")
    for a, b in PAIRS:
        if a in v and b in v:
            d = v[a] - v[b]
            se = 2 * d.std(0, ddof=1) / len(d) ** 0.5
            cells = (f"{m:+.1f} ± {s:.1f}" for m, s in zip(d.mean(0), se, strict=True))
            print(f"| {a} − {b} | " + " | ".join(cells) + " |")


if __name__ == "__main__":
    main([Path(x) for x in sys.argv[1:]])
