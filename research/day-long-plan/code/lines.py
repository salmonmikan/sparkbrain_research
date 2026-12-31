"""Do the lines of notes/measures_20261231.md tell fields apart? Tried on the saved small tries.

    python research/day-long-plan/code/lines.py

Reads results/aged (used wirings, no claim). For every life before the second order:
learning = (share of the second order that gets in) - half of the same in a newborn field;
kept     = (first order after the second) - half of the first order before it.
A line is met when the lower end of the interval over wirings is above 0, missed when the upper
end is below 0, open otherwise. Last column: wirings needed for a half width of 0.10.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE.parent / "assembly-chain/code"))

from weaker import t_quantile  # noqa: E402

LEVEL = 0.9875  # four words, 5 % in all
KINDS = ("new", "first20", "idle30", "spaced30", "dense30", "fade30", "zero30", "roomy30")


def interval(x: np.ndarray, level: float = LEVEL) -> tuple[float, float, float]:
    half = t_quantile(level, len(x) - 1) * x.std(ddof=1) / len(x) ** 0.5
    return float(x.mean()), float(x.mean() - half), float(x.mean() + half)


def verdict(low: float, high: float) -> str:
    return "met" if low > 0 else "missed" if high < 0 else "open"


def needed(sd: float, half: float = 0.10) -> int:
    n = 3
    while t_quantile(LEVEL, n - 1) * sd / n**0.5 > half:
        n += 1
    return n


def main() -> None:
    runs = [json.loads(p.read_text()) for p in sorted(HERE.glob("results/aged/*/summary.json"))]
    runs = [r for r in runs if r["usable"]]
    print(f"{len(runs)} wirings, {LEVEL:.2%} intervals")
    newborn = np.array([r["second_new"][1] for r in runs])
    for kind in KINDS:
        got = np.array([r[f"second_{kind}"][1] for r in runs])
        first = np.array([r[f"first_{kind}"] for r in runs])
        for name, x in (("learning", got - newborn / 2), ("kept", first[:, 1] - first[:, 0] / 2)):
            if name == "kept" and kind in ("new", "idle30"):
                continue  # nothing was taught before
            mean, low, high = interval(x)
            line = f"{kind:9} {name:9} {mean:+.2f} [{low:+.2f}, {high:+.2f}] {verdict(low, high):7}"
            print(f"{line} {int((x > 0).sum())}/{len(x)} wirings, needs {needed(x.std(ddof=1))}")


if __name__ == "__main__":
    main()
