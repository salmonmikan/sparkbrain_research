"""Does the taught order survive when the opposite order is taught after it?

    python research/replay-consolidation/code/over.py --out DIR --topology 9201
    python research/replay-consolidation/code/over.py --out DIR --check       # from raw
    python research/replay-consolidation/code/over.py --out DIR --across ROOT # all wirings
    ... --across ROOT --rerun   # run every wiring of ROOT again (into DIR), then combine those

A field is taught one order (the first), 20 minutes pass, and the opposite order (the second) is
taught in the same way over the same three places. What differs is what comes before the second:

  fresh    the first order, no 20 minutes
  silent   the first order, then 20 minutes in which nothing fires
  kept     the first order, then 20 minutes of the field's own replay (the rule so far)
  hard     as kept, but that replay counts as use as weakly as it teaches (harden.IDLE_USE)
  never    no first order, then 20 minutes of the field's own firing
  alone    neither: the second order in a new field

Both ways are read before the second order is taught and after each of CYCLES of it.
Read as in keep.py. Lines: ../notes/exp3_plan_*.md.
"""

from __future__ import annotations

import ctypes as ct
import dataclasses
from typing import Any

import keep
import numpy as np
from grown import WIDE
from harden import IDLE_USE
from keep import TAUGHT, order, relay

FIRST = 9201
KINDS = ("fresh", "silent", "kept", "hard", "never", "alone")
WAIT_S, WAKE_MS = 1200, 3000
CYCLES = (0, 20, 80)  # of the second order when it is read; 20 is what the first one got


def life(args: tuple[Any, ...]) -> tuple[np.ndarray, np.ndarray]:
    """rows (kind, time, poke, branch, place, ms) and about (kind, time, 5 of keep.read)."""
    seed, arm, topology, owner, physics, who, _ = args
    about = np.zeros((len(KINDS), len(CYCLES), 5), np.float32)
    rows = [np.zeros((0, 6), np.int64)]
    if arm not in TAUGHT:
        return rows[0], about
    keep.install()
    second = TAUGHT[1 - TAUGHT.index(arm)]
    for i, kind in enumerate(KINDS):
        first = "none" if kind in ("never", "alone") else arm
        rest = CYCLES[-1] * order.EVERY_MS + (len(CYCLES) - 1) * order.REST_MS
        quiet = WAIT_S * 1000 + WAKE_MS + rest
        live, *_ = keep.teach(seed, first, topology, physics, quiet)
        wait(live, kind)
        for k, done in enumerate(CYCLES):
            if k:
                for pokes in relay.cycles(second, seed, done - CYCLES[k - 1]):
                    live.inject(pokes)
                    live.run(order.EVERY_MS)
                live.run(order.REST_MS)
            seen = keep.learned(live, topology, physics)
            got, about[i, k] = keep.read(seed, topology, physics, owner, who, *seen)
            rows.append(np.insert(got, [0, 0], [i, k], 1))
    return np.concatenate(rows), about


def wait(live: Any, kind: str) -> None:
    """The 20 minutes, then a moment for the field to be itself again."""
    if kind == "silent":
        when = np.zeros(live.lib.sim_ms(live.ptr) + 1, np.int32)
        at = when.ctypes.data_as(ct.c_void_p)
        live.lib.sim_noise(live.ptr, at, 0)
        keep.hear(live, np.zeros(0), np.zeros(0, np.int32), WAIT_S * 1000)
        live.lib.sim_noise(live.ptr, at, 1)
    elif kind not in ("fresh", "alone"):
        if kind == "hard":
            live.switch(dataclasses.replace(WIDE, idle_use=IDLE_USE))
        live.run(WAIT_S * 1000)
        live.switch(WIDE)
    live.run(WAKE_MS)


def collect(seeds: list[int], topology: int, jobs: int, times: tuple[int, ...]) -> dict[str, Any]:
    if tuple(times) != CYCLES:
        raise ValueError("here these are the cycles, and fixed")
    return keep.collect(seeds, topology, jobs, times, life)


def summarise(raw: dict[str, Any], topology: int) -> dict[str, Any]:
    """first: the way taught first; second: the opposite one, taught second."""
    out: dict[str, Any] = {"topology": topology, "usable": bool(raw["usable"])}
    if not out["usable"]:
        return out
    boot, got = order.exp1.boot, keep.through(raw, len(KINDS))
    for i, kind in enumerate(KINDS):
        for k, when in enumerate(CYCLES):
            for w, way in enumerate(("first", "second")):
                ran = sum(got["relay"][a, :, i, k, a ^ w] for a in range(2)) / 2
                out[f"{way}_{kind}_{when}"] = boot(ran)
                x = [raw["about"][a, :, i, k, 1 + (a ^ w)].mean() for a in range(2)]
                out[f"{way}_w_{kind}_{when}"] = round(float(np.mean(x)), 3)
            inside = raw["about"][:2, :, i, k, 3].mean()
            out[f"inside_w_{kind}_{when}"] = round(float(inside), 3)
    return out


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    return keep.means(rows, (), 0.95)


def main() -> None:
    config = {"times_s": CYCLES, "kinds": KINDS, "wait_s": WAIT_S, "idle_use": IDLE_USE}
    keep.run("over.py", __doc__, FIRST, [1808, 1812], config, collect, summarise, over_wirings)


if __name__ == "__main__":
    main()
