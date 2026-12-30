"""Looked at after experiment 9, on the pilot's seeds: exploration, no evidence.

    python research/similar-stimuli/code/extra9.py --out OUT.json          # about 30 minutes
    python research/similar-stimuli/code/extra9.py --out OUT.json --rows FILE [FILE ...]

A limit to the record (cap) also spares less. Does sparing less without a limit do the same?
half15, half20 and half30 lose 0.25 / (1 + (right - wrong) / 15, 20 or 30), with no limit.
"""

from __future__ import annotations

import argparse
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import exp9

# isort: split
import numpy as np
from proven import Prove

HALVES = (15, 20, 30)
exp9.ARMS |= {f"half{h}": (exp9.CHOSEN, Prove(half=float(h))) for h in HALVES}
ARMS = ("proven", "second", "cap", *(f"half{h}" for h in HALVES))
ASKED = {"swap": "gone_soon", "turn": "old_early"}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--rows", type=Path, nargs="*", help="lives already lived, one to a line")
    p.add_argument("--jobs", type=int, default=4)
    a = p.parse_args()
    if a.rows:
        rows = [json.loads(line) for f in a.rows for line in f.read_text().splitlines()]
    else:
        todo = [(s, m, 900 + s % 8, x) for s in range(420, 444) for x in ASKED for m in ARMS]
        with Pool(a.jobs) as pool:
            rows = pool.map(exp9.job, todo, chunksize=1)
    got: dict[str, dict[str, dict[int, float]]] = {}
    for r in rows:
        if r["part"] in ASKED and r["arm"] in ARMS:
            value = exp9.measure(r)[ASKED[r["part"]]]
            got.setdefault(r["part"], {}).setdefault(r["arm"], {})[r["seed"]] = value
    s: dict[str, Any] = {}
    for part, name in ASKED.items():
        lives = got[part]
        s[name] = {m: round(float(np.mean(list(lives[m].values()))), 4) for m in ARMS}
        for m in ARMS:
            for other in ("proven", "cap"):
                if m != other:
                    d = np.array([lives[m][x] - lives[other][x] for x in sorted(lives[m])])
                    half = 1.96 * d.std(ddof=1) / len(d) ** 0.5  # over lives, not wirings
                    s[name][f"{m}-{other}"] = [round(float(d.mean()), 4), round(float(half), 4)]
    a.out.write_text(json.dumps(s, indent=1) + "\n")


if __name__ == "__main__":
    main()
