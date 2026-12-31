"""The changing day of again.py, with cues that are never quite the same.

    python research/runtime-endurance/code/wobble.py --out OUT --wirings 41

As again.py (``swap``), but with the chance ``--wobble`` a cue comes changed (``--how``): one of
its three places is another one of the same half (other), stays away (less), or one more comes
(more), drawn anew at every touch. What follows is exact. It is asked with the cues as they are
meant (as in again.py) and is judged by the same numbers.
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

HOW = ("other", "less", "more")


def wobbled(cue: tuple[int, ...], half: np.ndarray, rng: np.random.Generator,
            how: str = "other") -> tuple[int, ...]:  # fmt: skip
    away = int(rng.integers(len(cue))) if how != "more" else -1
    other = [int(p) for p in half if p not in cue]
    more = [other[int(rng.integers(len(other)))]] if how != "less" else []
    return tuple(sorted([*(p for i, p in enumerate(cue) if i != away), *more]))


def lived(args: tuple[str, str, int, int, float, str]) -> dict[str, Any]:
    name, day, wiring, hours, chance, how = args
    half = World(wiring).halves[0]
    rng = np.random.default_rng([wiring, 9])

    class Wobbly(LateLife):
        def pair(self, what: Pair, label: str = "") -> None:
            if rng.random() < chance:
                what = (wobbled(what[0], half, rng, how), what[1])
            super().pair(what, label)

        def told(self) -> dict[str, Any]:
            """The places each Spark listens to, those it foretells, and if it is held back."""
            at = {u: p for p, u in enumerate(self.receptors)}
            return {"ears": [[sorted(at[u] for u in s.source if u in at),
                              sorted(at[u] for u in s.target if u in at),
                              int(self.held.get(s.number, 0.0) >= 0.5)]
                             for s in self.sparks]}  # fmt: skip

    again.LateLife = Wobbly  # type: ignore[misc]
    return again.lived((name, day, wiring, hours)) | {"wobble": chance, "how": how}


def named(arm: str, day: str, how: str, wobble: float, wiring: int) -> str:
    """The file of one life; ``swap``, the day of experiment 4, goes unnamed."""
    which = "" if day == "swap" else f"{day}_"
    return f"{arm}_{which}{how}{round(100 * wobble):03d}_{wiring}.json.gz"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--arms", nargs="+", default=["refill", "refill-stay", "refill-near"])
    ap.add_argument("--day", default="swap", choices=list(again.DAYS))
    ap.add_argument("--wobble", type=float, nargs="+", default=[0.5])
    ap.add_argument("--how", nargs="+", default=["other"], choices=HOW)
    ap.add_argument("--wirings", type=int, nargs="+", required=True)
    ap.add_argument("--hours", type=int, default=24)
    ap.add_argument("--jobs", type=int, default=3)
    a = ap.parse_args()
    lives = a.out / "lives"
    lives.mkdir(parents=True, exist_ok=True)

    if any(abs(100 * c - round(100 * c)) > 1e-9 for c in a.wobble):
        ap.error("--wobble takes whole percents (0.05, 0.5): they name the result files")

    def at(arm: str, how: str, wobble: float, wiring: int) -> Path:
        return lives / named(arm, a.day, how, wobble, wiring)

    todo = [(arm, a.day, w, a.hours, c, how)
            for w in a.wirings for how in a.how for c in a.wobble for arm in a.arms
            if not at(arm, how, c, w).exists()]  # fmt: skip
    with Pool(a.jobs, maxtasksperchild=1) as pool:
        for r in pool.imap_unordered(lived, todo):
            path = at(r["arm"], r["how"], r["wobble"], r["wiring"])
            text = json.dumps(r, separators=(",", ":")).encode()
            path.with_suffix(".tmp").write_bytes(gzip.compress(text, mtime=0))
            path.with_suffix(".tmp").replace(path)
            print(path.name, round(r["took_s"]), "s", flush=True)


if __name__ == "__main__":
    main()
