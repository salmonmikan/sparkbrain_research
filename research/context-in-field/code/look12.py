"""Counted after the fact: which wirings still lose the scene in experiment 12."""

from __future__ import annotations

import gzip
import json
from collections import Counter
from pathlib import Path

import numpy as np
from mended import quantities

HERE = Path(__file__).resolve().parents[1] / "results"
KEYS = ("turn_4", "stay_5", "turn_first_5")


def given_back(row: dict) -> list[str]:
    """What each seat that was given back had been taken with."""
    real = [{(tuple(c), tuple(r)) for c, r in row["pairs"][3 * s : 3 * s + 3]} for s in range(4)]
    kinds = []
    for t, ear in row["gone"]:
        on = [on for at, e, on in row["taken"] if e == ear and at <= t][-1]
        pairs = {(tuple(c), tuple(r)) for c, r in on}
        kinds.append("whole" if pairs in real else "short"
                     if any(pairs <= r for r in real) else "mixed")  # fmt: skip
    return kinds


def main() -> None:
    rows: dict[str, list] = {}
    back: dict[str, Counter] = {"give": Counter(), "give_slip": Counter()}
    for part in ("exp12_a", "exp12_b"):
        with gzip.open(HERE / part / "raw.jsonl.gz", "rt") as lines:
            for line in lines:
                row = json.loads(line)
                rows.setdefault(row["arm"], []).append((row["seed"], quantities(row)))
                if row["arm"] in back:
                    back[row["arm"]].update(given_back(row))
    for arm in ("give", "mended", "found", "give_slip", "mended_slip"):
        seeds = [s for s, _ in rows[arm]]
        got = {k: np.array([q.get(k, 0) for _, q in rows[arm]])
               for k in (*KEYS, "mixed", "short", "seats", "gone", "all_four", "lost")}  # fmt: skip
        groups = (
            ("no mixed seat", got["mixed"] == 0),
            ("one", got["mixed"] == 1),
            ("two or more", got["mixed"] > 1),
            ("a seat given back", got["gone"] > 0),
            ("none given back", got["gone"] == 0),
        )
        for name, mask in groups:
            if mask.any():
                means = {k: round(float(got[k][mask].mean()), 2) for k in KEYS}
                print(arm, name, int(mask.sum()), means)
        for line in (0.5, 0.9):
            low = got["stay_5"] < line
            print(arm, f"stay_5 < {line}:", int(low.sum()), "with a mixed seat",
                  int((low & (got["mixed"] > 0)).sum()))  # fmt: skip
        lost = [(s, *(round(float(got[k][i]), 2) for k in ("stay_5", "mixed", "all_four")))
                for i, s in enumerate(seeds) if got["lost"][i]]  # fmt: skip
        if not arm.endswith("_slip"):
            print(arm, "lost (seed, stay_5, mixed, all four):", lost)
    print("seats given back, by what they had been taken with:", back)


if __name__ == "__main__":
    main()
