"""The day of experiment 1 with the forms of late.py: which continuation comes first?

    python research/runtime-endurance/code/relearn.py --out OUT
    python research/runtime-endurance/code/judge2.py OUT   # sums up

The same 24 hours as day.py, in the same order. At the hours of ``LOOK``, on copies:

recall  for each set: [early, whole], early = the first 9 ms of the 16 (until 3 ms after the
        rest is due), what Sparks hold of it (with them minus without them)
learn   a set never seen comes for 2 minutes: the same, right after
fresh   a set never seen comes for 10 minutes (one), then other places follow its cues for 10
        minutes (two), then 20 minutes nothing (rest), then the first ones again for 10 minutes
        (back). At each of the four ends: [new early, new whole, old early, old whole], new =
        the places that follow in two, old = those of one
turn    two and back for the set that comes all day: A, after 18 the other way round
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
from day import HOUR, MINUTE, TRIES, World, come, draw
from late import FORMS, LateLife
from life import WINDOW, Life, Pair

FEW = ("full-late", "full-spoke", "full-lot", "full-weak")  # in the first 8 wirings only
LOOK = (1, 2, 4, 6, 9, 12, 14, 16, 18, 20, 22, 24)


def ask(life: LateLife, sets: list[list[Pair]], seed: int) -> list[list[float]]:
    """[early, whole] of each set, with the Sparks minus without them"""
    bare = life.copy(0, learns=False)
    for s in bare.sparks:
        bare.lib.sim_death(bare.ptr, s.unit)
    bare.sparks, bare.held = [], {}
    got = _ask(life, sets, seed) - _ask(bare, sets, seed)
    return [[round(float(x), 4) for x in row] for row in got]


def _ask(life: Life, sets: list[list[Pair]], seed: int) -> np.ndarray:
    hits: dict[tuple[int, ...], np.ndarray] = {}
    for cue in dict.fromkeys(p[0] for s in sets for p in s):
        hits[cue] = np.zeros((2, len(life.receptors)))
        for k in range(TRIES):
            noise = int(np.random.SeedSequence([seed, k]).generate_state(1)[0])
            twin = life.copy(noise, learns=False)
            twin.run(200)
            twin.inject([(0.0, r, 3.0) for r in cue])
            twin.run(18)
            twin.counts[:] = 0
            for part, ms in enumerate((9, 7)):
                twin.run(ms)
                hits[cue][part] += twin.counts[life.receptors] / TRIES
    out = np.zeros((len(sets), 2))
    for i, s in enumerate(sets):
        for part in range(2):
            came = np.array([[hits[a[0]][part][list(b[1])].mean() for b in s] for a in s])
            n = len(s)
            out[i, part] = np.trace(came) / n - (came.sum() - np.trace(came)) / (n * n - n)
    return out


def look(life: LateLife, world: World, seed: int, hour: int) -> dict[str, Any]:
    known = ["E", "A", "B", "C", "A2"] + [f"N{h}" for h in range(12, 24) if h < hour]
    got = ask(life, [world.sets[k] for k in known], seed)
    out: dict[str, Any] = {
        "hour": hour,
        "sparks": len(life.sparks),
        "born": life.born,
        "held": sum(h >= 0.5 for h in life.held.values()),
        "judged": list(life.judged),
        "recall": dict(zip(known, got, strict=True)),
    }
    rng = np.random.default_rng([seed, 2, hour])
    new, one = draw(rng, world.halves), draw(rng, world.halves)
    two = world.other(one, rng)
    noise = int(rng.integers(2**31))
    twin = life.copy(noise, learns=True)
    come(twin, new, "new", 2 * MINUTE, rng)
    out["learn"] = ask(twin, [new], seed + 1)[0]

    def both(x: LateLife, a: list[Pair], b: list[Pair], k: int) -> list[float]:
        return sum(ask(x, [a, b], seed + k), [])

    twin = life.copy(noise + 1, learns=True)
    ends = []
    for k, (which, label) in enumerate(((one, "one"), (two, "two"), (None, ""), (one, "one"))):
        if which:
            come(twin, which, label, 10 * MINUTE, rng)
        else:
            twin.run(20 * MINUTE)
        ends.append(both(twin, two, one, 2 + k))
    out["fresh"] = ends
    then = ("A", "A2") if hour <= 18 else ("A2", "A")
    was, will = (world.sets[k] for k in then)
    twin = life.copy(noise + 2, learns=True)
    come(twin, will, "will", 10 * MINUTE, rng)
    ends = [both(twin, will, was, 6)]
    come(twin, was, "was", 10 * MINUTE, rng)
    out["turn"] = [*ends, both(twin, will, was, 7)]
    return out


def lived(args: tuple[str, int, int, int]) -> dict[str, Any]:
    name, wiring, seed, hours = args
    began = time.time()
    world = World(seed)
    life = LateLife(FORMS[name], seed, wiring)
    rng = np.random.default_rng([seed, 3])
    life.run(10_000)
    life.counts[:] = 0
    start, hz, rows = life.t, [], []
    for what, minutes in world.plan():
        for _ in range(minutes // 10):
            if what:
                come(life, world.sets[what], what, 10 * MINUTE, rng)
            else:
                life.run(10 * MINUTE)
            hz.append(round(float(life.counts.sum() / 128 / 600), 4))
            life.counts[:] = 0
            hour, over = divmod(life.t - start, HOUR)
            if over == 0 and hour in LOOK:
                rows.append(look(life, world, seed, hour))
            if over == 0 and hour == hours:
                return {"arm": name, "wiring": wiring, "seed": seed, "hours": rows, "hz": hz,
                        "took_s": time.time() - began,
                        "top_hz": life.top / 128 * 1000 / WINDOW}  # fmt: skip
    raise ValueError("the day has 24 hours")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--arms", nargs="+", default=list(FORMS), choices=list(FORMS))
    ap.add_argument("--wirings", type=int, nargs="+", default=list(range(12200, 12216)))
    ap.add_argument("--few", type=int, default=8, help="wirings for the forms in FEW")
    ap.add_argument("--hours", type=int, default=24)
    ap.add_argument("--jobs", type=int, default=3)
    a = ap.parse_args()
    lives = a.out / "lives"
    lives.mkdir(parents=True, exist_ok=True)
    todo = []
    for i, w in enumerate(a.wirings):
        for arm in a.arms:
            if i >= a.few and arm in FEW:
                continue
            if not (lives / f"{arm}_{w}.json.gz").exists():
                todo.append((arm, w, w, a.hours))
    with Pool(a.jobs) as pool:
        for r in pool.imap_unordered(lived, todo):
            at = lives / f"{r['arm']}_{r['wiring']}.json.gz"
            text = json.dumps(r, separators=(",", ":")).encode()
            at.with_suffix(".tmp").write_bytes(gzip.compress(text, mtime=0))
            at.with_suffix(".tmp").replace(at)
            print(at.name, round(r["took_s"]), "s", flush=True)


if __name__ == "__main__":
    main()
