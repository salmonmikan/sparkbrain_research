"""Can the field of experiment 6 that yields still be taught after ten minutes on its own?

    python research/spontaneous-recall/code/long.py --out DIR --topology 9800
    python research/spontaneous-recall/code/long.py --out DIR --check       # from raw
    python research/spontaneous-recall/code/long.py --out DIR --across ROOT # all wirings

The field counts its own firing as use for how slowly a connection fades, but not for how little
it gives way ("yields" in stay.py). One field lives WAIT_MS without input. Copies of it are taught
two orders at the start of that life ("start") and at its end ("long"), so the two are the same
field at two ages. Teaching and reading as in stay.py.
Lines: ../notes/exp7_plan_20261231.md.
"""

from __future__ import annotations

import dataclasses
import os
import pickle
import sys
from collections.abc import Callable
from multiprocessing import Pool
from typing import Any

import cue
import late
import numpy as np
import stay
from late import PHYSICS, SETTLE_MS, amount, grow, grown, order, two, two_recall

FIRST, NEEDED, SEEDS = 9800, 24, (2000, 2008)
WAIT_MS = 600_000
MODES = ("start", "long")
ABOUT = ("hz", "_", "moved", "links")
ARMS = [(p, m) for p in two.PAIRS for m in MODES]


def aside(work: Callable[..., Any], *args: Any) -> Any:
    """``work(*args)`` in a copy of this process: the field here is left as it is."""
    r, w = os.pipe()
    pid = os.fork()
    if pid == 0:
        code = 1
        try:
            os.close(r)
            with os.fdopen(w, "wb") as out:
                pickle.dump(work(*args), out)
            code = 0
        finally:
            os._exit(code)
    os.close(w)
    with os.fdopen(r, "rb") as got:
        data = got.read()
    if os.waitpid(pid, 0)[1] != 0:
        raise RuntimeError("a copy of a field failed")
    return pickle.loads(data)


def taught(live: Any, keys: list[Any], first: np.ndarray, args: tuple[Any, ...]) -> Any:
    """The field is taught, and read as in stay.life. "moved": the share of the weight of the
    old connections that has gone to other ones since the start of the life."""
    seed, arm, topology, groups, places, quiet = args
    now = live._get()[0][: len(keys)]
    moved = float(np.abs(now / now.sum() - first / first.sum()).sum() / 2)
    for pokes in two_recall.cycles(arm, seed, places):
        live.inject(pokes)
        live.run(order.EVERY_MS)
    live.run(order.REST_MS)
    old = dict(zip(keys, live._get()[0][: len(keys)].copy(), strict=True))
    new = grow.born(live).copy()
    f = cue.held(topology, 7_000_000 + seed, SETTLE_MS + quiet, old, new)
    link = cue.links(f, groups)
    free, high = cue.free(f, groups, quiet)
    return free, [*high, moved, len(new)], link


def life(args: tuple[Any, ...]) -> list[tuple[Any, ...]]:
    """One field at both ages, in the order of ARMS."""
    seed, topology, owner, who, at, quiet, wait = args
    places = {p: range(s, s + two.SIZE) for p, s in at.items()}
    groups = [np.flatnonzero(owner == j) for j in who]
    stay.install()
    ref = order.Field(PHYSICS, 0, 1, topology)
    teaching = max(len(two_recall.cycles(p, seed, places)) for p in two.PAIRS) * order.EVERY_MS
    total = order.TRAIN_SETTLE_MS + wait + teaching + order.REST_MS
    mech = order.UsePlasticity(dataclasses.replace(grown.WIDE, idle_use=stay.COUNTED["yields"]))
    live = order.FastLive(PHYSICS, 1_000_000 + seed, mech, total, topology)
    grow.use(live, ref.src, ref.dst, ref.w, two.GROWTH["grow"], seed, PHYSICS.width)
    live.lib.sim_apart(live.ptr)
    links = zip(ref.src, ref.dst, ref.w, strict=True)
    keys = sorted((int(s), int(t)) for s, t, w in links if w > 0)
    first = live._get()[0][: len(keys)].copy()
    live.run(order.TRAIN_SETTLE_MS)
    out = {}
    for mode in MODES:
        if mode == "long":
            live.run(wait)
        for arm in two.PAIRS:
            job = (seed, arm, topology, groups, places, quiet)
            out[arm, mode] = aside(taught, live, keys, first, job)
    return [out[a] for a in ARMS]


def collect(
    seeds: list[int], topology: int, jobs: int, quiet: int, wait: int, life: Any, arms: Any
) -> dict[str, Any]:
    """As late.collect, with one job for all arms of a life."""
    with Pool(jobs) as pool:
        raw = two_recall.places_of(pool, seeds, topology)
        found = two.held_out(raw)
        if found["usable"]:
            who = [found["place_assembly"][p] for p in two.NAMES]
            job = (topology, raw["owner"], who, found["at"], quiet, wait)
            lives = pool.map(life, [(s, *job) for s in seeds], chunksize=1)
            raw |= late.gathered([x[a] for a in range(len(arms)) for x in lives], len(seeds), quiet)
    return raw


# ---------------------------------------------------------------- the lines of the plan

LEVEL, LITTLE = 0.95, 0.1


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Mean over wirings with a t interval, and the answer."""

    def col(k: str) -> np.ndarray:
        return np.array([r[k] for r in rows], float)

    skip = ("topology", "usable", "at", "place_assembly", "runaway")
    out: dict[str, Any] = {"wirings": len(rows), "runaway": int(col("runaway").sum())}
    out |= {k: amount.interval(col(k), LEVEL) for k in rows[0] if k not in skip}
    for k in ("up", "own", "clean"):
        out[f"{k}_start_over_long"] = amount.interval(col(f"{k}_start") - col(f"{k}_long"), LEVEL)
    _, low, high = out["up_start_over_long"]
    loses, little = low > 0, high < LITTLE
    answer = {
        (False, True): "stays",
        (True, True): "loses_little",
        (True, False): "loses",
        (False, False): "open",
    }[loses, little]
    return out | {"answer": answer}


if __name__ == "__main__":
    late.main(sys.modules[__name__])
