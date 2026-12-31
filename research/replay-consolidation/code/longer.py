"""A field that took in a second order loses part of it in its next 20 minutes alone (after.py).
Does that go on, and is it because the first order is in there too?

    python research/replay-consolidation/code/longer.py --out DIR --topology 9701
    python research/replay-consolidation/code/longer.py --out DIR --check       # from raw
    python research/replay-consolidation/code/longer.py --out DIR --across ROOT # all wirings
    ... --across ROOT --rerun   # run every wiring of ROOT again (into DIR), then combine those

As f10 of give.py up to the 80 rounds of the second order, then left alone for the longest of
the times; read at each of them. "two" had learned the opposite order first, "one" nothing: it
lived through the same time untaught. Lines: ../notes/exp6_plan_*.md.
"""

from __future__ import annotations

import dataclasses
from typing import Any

import give
import keep
import numpy as np
import over
from after import MORE_MS
from grown import WIDE
from keep import TAUGHT, order, relay

FIRST, NEEDED = 9701, 40
KINDS, TIMES_S = ("two", "one"), (0, 1200, 4800)  # the small try had 3600 too
LEVEL, SAME = 1 - 0.05 / 3, 0.05
PAIRS = ("first_later", "second_later", "sharing")


def life(args: tuple[Any, ...]) -> tuple[np.ndarray, np.ndarray]:
    seed, arm, topology, owner, physics, who, times = args
    about = np.zeros((len(KINDS), len(times), 5), np.float32)
    rows = [np.zeros((0, 6), np.int64)]
    if arm not in TAUGHT:
        return rows[0], about
    give.install()
    second = TAUGHT[1 - TAUGHT.index(arm)]
    total = MORE_MS + times[-1] * 1000 + len(times) * over.WAKE_MS
    for i, before in enumerate((arm, "none")):
        live = give.lived(seed, before, topology, physics, "f10", total)
        for pokes in relay.cycles(second, seed, over.CYCLES[-1]):
            live.inject(pokes)
            live.run(order.EVERY_MS)
        live.run(order.REST_MS)
        for k, at in enumerate(times):
            if k:
                live.switch(dataclasses.replace(WIDE, idle_use=give.COUNTS["f10"]))
                live.run((at - times[k - 1]) * 1000)
                live.switch(WIDE)
                live.run(over.WAKE_MS)
            seen = keep.learned(live, topology, physics)
            got, about[i, k] = keep.read(seed, topology, physics, owner, who, *seen)
            rows.append(np.insert(got, [0, 0], [i, k], 1))
    return np.concatenate(rows), about


def collect(seeds: list[int], topology: int, jobs: int, times: tuple[int, ...]) -> dict[str, Any]:
    if times[0] != 0 or len(times) < 3:
        raise ValueError("starts at 0 and needs two later times")
    return keep.collect(seeds, topology, jobs, times, life)


def summarise(raw: dict[str, Any], topology: int) -> dict[str, Any]:
    """first, second: as over.py (in "one" the first was never taught); lesser: the weaker of the
    two in each life."""
    out: dict[str, Any] = {"topology": topology, "usable": bool(raw["usable"])}
    if not out["usable"]:
        return out
    boot, got, ran = order.exp1.boot, keep.through(raw, len(KINDS)), {}
    times = [int(t) for t in raw["times_s"]]
    for i, kind in enumerate(KINDS):
        for k, at in enumerate(times):
            ways = [np.stack([got["relay"][a, :, i, k, a ^ w] for a in range(2)]) for w in (0, 1)]
            both = {"first": ways[0], "second": ways[1], "lesser": np.minimum(*ways)}
            for name, x in both.items():
                ran[name, kind, at] = x.mean(0)
                out[f"{name}_{kind}_{at}"] = boot(x.mean(0))
    soon, last = times[1], times[-1]
    for name in ("first", "second"):
        out[f"{name}_later"] = boot(ran[name, "two", last] - ran[name, "two", soon])
    lost = {k: ran["second", k, last] - ran["second", k, 0] for k in KINDS}
    out["sharing"] = boot(lost["two"] - lost["one"])
    return out


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The lines of the plan."""
    out = keep.means(rows, PAIRS, LEVEL)

    def way(x: list[float]) -> str:
        return "stays" if x[1] > -SAME else "sinks" if x[2] < 0 else "open"

    out["verdict"] = {
        "first": way(out["first_later"]),
        "second": way(out["second_later"]),
        "sharing": out["sharing"][2] < 0,
        "no_sharing": out["sharing"][1] > -SAME,
    }
    return out


def main() -> None:
    config = {"times_s": TIMES_S, "kinds": KINDS, "level": LEVEL}
    told = collect, summarise, over_wirings, NEEDED
    keep.run("longer.py", __doc__, FIRST, [1820, 1824], config, *told)


if __name__ == "__main__":
    main()
