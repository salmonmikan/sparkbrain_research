"""The changing day of again.py, with cues that are never quite the same.

    python research/runtime-endurance/code/wobble.py --out OUT --wirings 41

As again.py (``swap``), but with the chance ``--wobble`` one of the three places of a cue is
another one of the same half, drawn anew at every touch. What follows is exact. It is asked with
the cues as they are meant (as in again.py) and is judged by the same numbers.
"""

from __future__ import annotations

import argparse
import gzip
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import again
import numpy as np
from day import World
from late import LateLife
from life import Pair


def wobbled(cue: tuple[int, ...], half: np.ndarray, rng: np.random.Generator) -> tuple[int, ...]:
    away = int(rng.integers(len(cue)))
    other = [int(p) for p in half if p not in cue]
    kept = [p for i, p in enumerate(cue) if i != away]
    return tuple(sorted([*kept, other[int(rng.integers(len(other)))]]))


def lived(args: tuple[str, str, int, int, float]) -> dict[str, Any]:
    name, day, wiring, hours, chance = args
    half = World(wiring).halves[0]
    rng = np.random.default_rng([wiring, 9])

    class Wobbly(LateLife):
        def pair(self, what: Pair, label: str = "") -> None:
            if rng.random() < chance:
                what = (wobbled(what[0], half, rng), what[1])
            super().pair(what, label)

    again.LateLife = Wobbly  # type: ignore[misc]
    return again.lived((name, day, wiring, hours)) | {"wobble": chance}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--arms", nargs="+", default=["refill", "refill-stay", "refill-near"])
    ap.add_argument("--day", default="swap", choices=list(again.DAYS))
    ap.add_argument("--wobble", type=float, nargs="+", default=[0.5])
    ap.add_argument("--wirings", type=int, nargs="+", required=True)
    ap.add_argument("--hours", type=int, default=24)
    ap.add_argument("--jobs", type=int, default=3)
    a = ap.parse_args()
    lives = a.out / "lives"
    lives.mkdir(parents=True, exist_ok=True)

    def at(arm: str, wobble: float, wiring: int) -> Path:
        return lives / f"{arm}_{a.day}{round(100 * wobble):03d}_{wiring}.json.gz"

    todo = [(arm, a.day, w, a.hours, c) for w in a.wirings for c in a.wobble for arm in a.arms
            if not at(arm, c, w).exists()]  # fmt: skip
    with Pool(a.jobs, maxtasksperchild=1) as pool:
        for r in pool.imap_unordered(lived, todo):
            path = at(r["arm"], r["wobble"], r["wiring"])
            text = json.dumps(r, separators=(",", ":")).encode()
            path.with_suffix(".tmp").write_bytes(gzip.compress(text, mtime=0))
            path.with_suffix(".tmp").replace(path)
            print(path.name, round(r["took_s"]), "s", flush=True)


if __name__ == "__main__":
    main()
