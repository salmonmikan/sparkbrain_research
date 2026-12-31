"""Counted after the fact for notes/exp12_20261231.md: how the number of quiet places moves from
reading to reading, in how many wirings it helps, and whether a wiring with more quiet places is
slower to notice a change.

python research/rule-reversal/code/look12.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
from exp12 import EVERY, FLIPS, quantities
from judge2 import HERE
from look3 import read
from look11 import by_arm
from run import boot


def ranks(x: np.ndarray) -> np.ndarray:
    return np.array([((x < v).sum() + (x <= v).sum() - 1) / 2 for v in x])


def together(x: np.ndarray, y: np.ndarray) -> list[float]:
    """Rank correlation over wirings, with the 95% interval of drawing the wirings again."""
    rng, n = np.random.default_rng(0), len(x)
    got = [np.corrcoef(ranks(x[i]), ranks(y[i]))[0, 1] for i in rng.integers(0, n, (2000, n))]
    low, high = np.nanquantile(got, [0.025, 0.975])
    return [round(float(v), 3) for v in (np.corrcoef(ranks(x), ranks(y))[0, 1], low, high)]


def spread(rows: list[dict[str, Any]]) -> dict[str, Any]:
    arms = by_arm(rows)
    q = {a: [quantities(r) for r in mine] for a, mine in arms.items()}
    v = {a: {k: np.array([x[k] for x in each]) for k in each[0]} for a, each in q.items()}
    out: dict[str, Any] = {}
    for a in ("hush", "all"):
        piled = np.array([[np.mean(at or [0]) for at in r["quiet"]] for r in arms[a]])
        # just before the first change, then just before each next one, and at the end
        turns = piled[:, [0, *range(2, 2 * FLIPS + 1, 2)]]
        out[a] = {
            "quiet_places_before_each_change_and_at_the_end": turns.mean(0).round(2).tolist(),
            "added_first_three_changes": boot(turns[:, 3] - turns[:, 0]),
            "added_last_three_changes": boot(turns[:, 6] - turns[:, 3]),
            "ahead_behind_plain": {
                k: [int((v[a][k] - v["plain"][k] > 1e-9).sum()),
                    int((v[a][k] - v["plain"][k] < -1e-9).sum())]
                for k in ("now_4", "now_16", "late_4", "late_16", "others_end", "stuck")
            },
            "more_quiet_goes_with": {
                k: together(v[a]["quiet_end"], v[a][k] - v["plain"][k])
                for k in ("late_4", "late_16", "others_end")
            },
        }  # fmt: skip
    out["to_and_fro"] = {
        a: {
            n: {
                way: boot(np.mean([x[f"now_{n}_{k}"] for k in which], 0))
                for way, which in (("away", (1, 3, 5)), ("back", (2, 4, 6)))
            }
            for n in ("4", "16")
        }
        for a, x in v.items()
    }
    out["visits_between_changes"] = EVERY
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    got = spread([r for b in ("a", "b") for r in read(a.results / f"exp12_flips_{b}")])
    text = json.dumps(got, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
