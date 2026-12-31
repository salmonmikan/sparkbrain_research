"""The changing day of again.py with a continuation that never comes back.

    python research/runtime-endurance/code/ever.py --out OUT --wirings 41

Every hour the cues of R get another continuation. For each cue it is one it never had, and it
shares at most one place of three with its last three. Eight more go on in the same way and never
come: k hours from now is to the present one what k hours ago is, only never seen. With
``--wobble`` the cues come with one place more, as in wobble.py.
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
import wobble
from day import World, draw
from life import Pair

HOURS, NEVER = 24, 8


def lasting(world: World, rng: np.random.Generator) -> tuple[list[list[Pair]], list[Pair]]:
    """R with a continuation for every hour and those that never come, and S."""
    rs = [draw(rng, world.halves)]

    def on(rng: np.random.Generator, until: int) -> None:
        while len(rs) < until:
            new = draw(rng, world.halves)
            if all(
                n[1] not in [r[i][1] for r in rs]
                and all(len(set(n[1]) & set(r[i][1])) <= 1 for r in rs[-3:])
                for i, n in enumerate(new)
            ):
                rs.append([(o[0], n[1]) for o, n in zip(rs[0], new, strict=True)])

    (later,) = rng.spawn(1)
    on(rng, HOURS)
    on(later, HOURS + NEVER)
    return rs, again.fresh(rng, world, rs[0])


def lived(args: tuple[str, int, int, float]) -> dict[str, Any]:
    arm, wiring, hours, chance = args
    again.lasting = lasting
    again.DAYS["ever"] = list(range(HOURS))
    return wobble.lived((arm, "ever", wiring, hours, chance, "more"))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--arms", nargs="+", default=["refill", "refill-stay"])
    ap.add_argument("--wobble", type=int, nargs="+", default=[0], choices=(0, 1))
    ap.add_argument("--wirings", type=int, nargs="+", required=True)
    ap.add_argument("--hours", type=int, default=HOURS)
    ap.add_argument("--jobs", type=int, default=3)
    a = ap.parse_args()
    lives = a.out / "lives"
    lives.mkdir(parents=True, exist_ok=True)

    def at(arm: str, chance: float, wiring: int) -> Path:
        return lives / f"{arm}_{'more' if chance else 'clean'}_{wiring}.json.gz"

    todo = [(arm, w, a.hours, float(c)) for w in a.wirings for c in a.wobble for arm in a.arms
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
