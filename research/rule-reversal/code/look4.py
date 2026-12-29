"""Counted after the fact for notes/exp4_20261229.md: how well the rule of a scene that was away
comes back, by how often that scene was heard wrongly meanwhile, and when a real change is learned.

python research/rule-reversal/code/look4.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
from exp4 import quantities
from judge4 import HERE
from look3 import read

SHARES = (
    ("never", 0, 0),
    ("once_or_twice", 1, 2),
    ("three_to_nine", 3, 9),
    ("ten_or_more", 10, 80),
)
SINCE = (80, 84, 88, 96, 112, "end")


def by_mishearing(rows: list[dict[str, Any]]) -> dict[str, dict[str, float]]:
    """Per wiring and scene: visits, of the 80 while it was away, in which it stood at one cue or
    more. The groups are those of ``plain``, so that every arm has the same wirings in a group."""
    got = {(r["arm"], r["seed"]): (r, quantities(r)) for r in rows}
    out: dict[str, dict[str, float]] = {}
    seeds = sorted({s for _, s in got})
    wrong = []
    for s in seeds:
        row = got["plain", s][0]
        least = np.array(row["stood"]).reshape(len(row["where"]), -1).min(1)
        wrong += [int((least[80:160] < 1).sum()), int((least[160:] < 1).sum())]
    for name, low, high in SHARES:
        k = [low <= w <= high for w in wrong]
        out[name] = {"times": sum(k)}
        for arm in dict.fromkeys(a for a, _ in got):
            first = [got[arm, s][1][q] for s in seeds for q in ("first0_160", "first1_end")]
            out[name][arm] = float(np.mean(np.array(first)[k])) if any(k) else -1.0
    return out


def changed(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for arm in dict.fromkeys(r["arm"] for r in rows):
        qs = [quantities(r) for r in rows if r["arm"] == arm]
        new = np.array([[1 - q[f"first_{t}"] for t in SINCE] for q in qs])
        out[arm] = {
            "new_rule_first": dict(
                zip(map(str, SINCE), new.mean(0).round(3).tolist(), strict=True)
            ),
            "wirings_that_switched": int((new[:, -1] > 0.5).sum()),
            "wirings": len(qs),
            "both_rules_kept": float(np.mean([min(q["here_end"], q["other_end"]) for q in qs])),
        }
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    got: dict[str, Any] = {}
    for b in ("a", "b"):
        back = read(a.results / f"exp4_back_{b}")
        life = {arm: [quantities(r) for r in back if r["arm"] == arm]
                for arm in dict.fromkeys(r["arm"] for r in back)}  # fmt: skip
        got[b] = {
            "back_by_mishearing": by_mishearing(back),
            "changed": changed(read(a.results / f"exp4_changed_{b}")),
            "life": {arm: {"sparks_alive": float(np.mean([q["alive_end"] for q in qs])),
                           "hz": float(np.mean([q["hz"] for q in qs])),
                           "hz_most_in_a_second": max(q["max_hz"] for q in qs),
                           "doubted_median": float(np.median([q["doubted"] for q in qs]))}
                     for arm, qs in life.items()},
        }  # fmt: skip
    text = json.dumps(got, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
