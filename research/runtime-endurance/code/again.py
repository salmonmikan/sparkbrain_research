"""24 hours in which the same cues change what follows them again and again.

    python research/runtime-endurance/code/again.py --out OUT

Every hour: R for 20 minutes, S for 10, a set never seen for 10, then 20 minutes nothing. The
cues of R stay; what follows them changes with the days of ``DAYS``. S never changes. On copies,
[early, whole] as in relearn.py for the continuations of R, for S and for the new set of this
hour: 10 s, half a minute and 10 minutes into each visit of R (few, half, ten), at its end (end),
after S and the new set (after) and just before the next visit (gone).
"""

from __future__ import annotations

import argparse
import gzip
import json
import time
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
from day import HOUR, MINUTE, World, come, draw
from late import FORMS, LateLife
from life import WINDOW, Pair
from relearn import ask

SEEN = (("few", 10_000), ("half", 20_000), ("ten", 19 * MINUTE // 2), ("end", 10 * MINUTE))
DAYS = {
    "swap": [0, 1],  # there and back, every hour
    "three": [0, 1, 2],  # three in turn
    "slow": [0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 1],  # after six hours each
    "steady": [0],
}


def fresh(rng: np.random.Generator, world: World, others: list[Pair]) -> list[Pair]:
    """A set none of whose cues is a cue of the others."""
    while True:
        new = draw(rng, world.halves)
        if not {tuple(sorted(p[0])) for p in new} & {tuple(sorted(p[0])) for p in others}:
            return new


def lasting(world: World, rng: np.random.Generator) -> tuple[list[list[Pair]], list[Pair]]:
    """R with its three continuations, and S."""
    rs = [draw(rng, world.halves)]
    while len(rs) < 3:  # the same cues, what follows shares at most one place of three
        new = draw(rng, world.halves)
        if all(len(set(n[1]) & set(o[1])) <= 1 for r in rs for n, o in zip(new, r, strict=True)):
            rs.append([(o[0], n[1]) for o, n in zip(rs[0], new, strict=True)])
    return rs, fresh(rng, world, rs[0])


def lived(args: tuple[str, str, int, int]) -> dict[str, Any]:
    name, day, wiring, hours = args
    began = time.time()
    world = World(wiring)
    rng = np.random.default_rng([wiring, 4])
    rs, s = lasting(world, rng)
    life = LateLife(FORMS[name], wiring, wiring)
    life.run(10_000)
    life.counts[:] = 0
    rows, hz = [], []

    def look(hour: int, new: list[Any]) -> list[list[float]]:
        return ask(life, [*rs, s, new], wiring * 100 + hour)

    order = DAYS[day]
    for hour in range(hours):
        now, new = order[hour % len(order)], fresh(rng, world, rs[0] + s)
        row: dict[str, Any] = {"hour": hour + 1, "now": now}
        for end, ms in SEEN:
            come(life, rs[now], f"R{now}", ms, rng)
            row[end] = look(hour, new)
        come(life, s, "S", 10 * MINUTE, rng)
        come(life, new, f"N{hour}", 10 * MINUTE, rng)
        row["after"] = look(hour, new)
        life.run(20 * MINUTE)
        row["gone"] = look(hour, new)
        row |= {"sparks": len(life.sparks), "held": sum(h >= 0.5 for h in life.held.values())}
        row |= getattr(life, "told", dict)()  # what wobble.py wants to see besides
        rows.append(row)
        hz.append(round(float(life.counts.sum() / 128 / (HOUR / 1000)), 4))
        life.counts[:] = 0
    return {"arm": name, "day": day, "wiring": wiring, "hours": rows, "hz": hz,
            "top_hz": life.top / 128 * 1000 / WINDOW, "took_s": time.time() - began}  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--arms", nargs="+", default=["refill", "refill-stay"], choices=list(FORMS))
    ap.add_argument("--days", nargs="+", default=["swap", "three", "slow"],
                    choices=list(DAYS))  # fmt: skip
    ap.add_argument("--wirings", type=int, nargs="+", required=True)
    ap.add_argument("--hours", type=int, default=24)
    ap.add_argument("--jobs", type=int, default=3)
    a = ap.parse_args()
    lives = a.out / "lives"
    lives.mkdir(parents=True, exist_ok=True)
    todo = [(arm, day, w, a.hours) for w in a.wirings for day in a.days for arm in a.arms
            if not (lives / f"{arm}_{day}_{w}.json.gz").exists()]  # fmt: skip
    with Pool(a.jobs) as pool:
        for r in pool.imap_unordered(lived, todo):
            at = lives / f"{r['arm']}_{r['day']}_{r['wiring']}.json.gz"
            text = json.dumps(r, separators=(",", ":")).encode()
            at.with_suffix(".tmp").write_bytes(gzip.compress(text, mtime=0))
            at.with_suffix(".tmp").replace(at)
            print(at.name, round(r["took_s"]), "s", flush=True)


if __name__ == "__main__":
    main()
