"""Afterwards, no line: how alike are M and m to the field itself, before anything is taught?

    python research/memory-to-memory/code/likeness.py

Likeness of two places = the cosine between how often each Assembly comes on for them (the screen
of experiment 2, less the trials without a poke). Prints the mean over the usable wirings for each
shift, and for the places of a way, which lie further apart.
"""

from __future__ import annotations

import json
from pathlib import Path

import alike
import numpy as np

RESULTS = Path(__file__).parents[1] / "results/exp2"
OTHERS = ("AM", "MB", "MD", "CN", "NB", "ND")


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    return float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))


def main() -> None:
    rows = []
    for d in sorted(RESULTS.glob("topology*")):
        s = json.loads((d / "summary.json").read_text())
        if not s["usable"]:
            continue
        with np.load(d / "raw.npz") as z:
            over = np.clip(z["screen"][1:] - z["screen"][0], 0, None)
        row = []
        for by in alike.SHIFTS[1:]:
            at = alike.shifted(s["at"], by)
            row.append(np.mean([cosine(over[at[p]], over[at[p.lower()]]) for p in "MN"]))
        row.append(np.mean([cosine(over[s["at"][a]], over[s["at"][b]]) for a, b in OTHERS]))
        rows.append(row)
    names = [f"{4 - by} receptors shared" for by in alike.SHIFTS[1:]] + ["other places"]
    for name, x in zip(names, np.mean(rows, 0), strict=True):
        print(f"{name}: {x:.2f}")


if __name__ == "__main__":
    main()
