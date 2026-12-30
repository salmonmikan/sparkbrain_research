"""Counting replay as use makes the order last. What does it cost when something new is taught?

    python research/replay-consolidation/code/over.py --out DIR --topology 9201
    python research/replay-consolidation/code/over.py --out DIR --check       # from raw
    python research/replay-consolidation/code/over.py --out DIR --across ROOT # all wirings
    ... --across ROOT --rerun   # run every wiring of ROOT again (into DIR), then combine those

A field is taught one order (the first) and then lives by itself for 20 minutes, its own firing
counting as use this strongly (as a share of what firing during input counts):

  c0 c01 c03 c10    0 (the rule so far), 0.01 (as harden.py), 0.03, 0.1
  alone             no first order and no 20 minutes

Then either nothing fires for SILENT_S ("silent"), or the opposite order (the second) is taught
over the same three places, and both are read after each of CYCLES of it (20 is what the first
one got). Read as in keep.py. Lines: ../notes/exp3_plan_*.md.
"""

from __future__ import annotations

import dataclasses
from typing import Any

import keep
import numpy as np
from grown import WIDE
from keep import TAUGHT, order, relay

FIRST = 9201
COUNTS = {"c0": 0.0, "c01": 0.01, "c03": 0.03, "c10": 0.1}
KINDS = (*COUNTS, "alone")
WAIT_S, SILENT_S, WAKE_MS = 1200, 600, 3000
CYCLES = (0, 20, 80)
STAGES = (*CYCLES, "silent")
JUDGED = CYCLES[-1]
FREE = 0.05  # a strength costs nothing if the second order loses less than this
LEVEL = 1 - 0.05 / 6
JUDGE = {"hold": ("first", "silent"), "cost": ("second", JUDGED)}
# name -> what is read, when, and the difference between which two
PAIRS = {f"{x}_{k}": (*at, k, "c0") for x, at in JUDGE.items() for k in ("c01", "c03", "c10")}


def life(
    args: tuple[Any, ...], kinds: tuple[str, ...] = KINDS, field: Any = None
) -> tuple[np.ndarray, np.ndarray]:
    """rows (kind, stage, poke, branch, place, ms) and about (kind, stage, 5 of keep.read)."""
    seed, arm, topology, owner, physics, who, _ = args
    about = np.zeros((len(kinds), len(STAGES), 5), np.float32)
    rows = [np.zeros((0, 6), np.int64)]
    if arm not in TAUGHT:
        return rows[0], about
    keep.install()
    second = TAUGHT[1 - TAUGHT.index(arm)]
    rest = CYCLES[-1] * order.EVERY_MS + (len(CYCLES) - 1) * order.REST_MS

    def look(i: int, k: int, live: Any) -> None:
        seen = keep.learned(live, topology, physics)
        got, about[i, k] = keep.read(seed, topology, physics, owner, who, *seen)
        rows.append(np.insert(got, [0, 0], [i, k], 1))

    field = field or lived
    for i, kind in enumerate(kinds):
        live = field(seed, arm, topology, physics, kind, rest)
        for k, done in enumerate(CYCLES):
            if k:
                for pokes in relay.cycles(second, seed, done - CYCLES[k - 1]):
                    live.inject(pokes)
                    live.run(order.EVERY_MS)
                live.run(order.REST_MS)
            look(i, k, live)
        if kind != "alone":
            live = field(seed, arm, topology, physics, kind, SILENT_S * 1000)
            keep.hear(live, np.zeros(0), np.zeros(0, np.int32), SILENT_S * 1000)
            look(i, len(CYCLES), live)
    return np.concatenate(rows), about


def lived(seed: int, arm: str, topology: int, physics: Any, kind: str, more_ms: int) -> Any:
    """The field after its 20 minutes and a moment under the usual rule."""
    if kind == "alone":
        return keep.teach(seed, "none", topology, physics, more_ms)[0]
    live = keep.teach(seed, arm, topology, physics, WAIT_S * 1000 + WAKE_MS + more_ms)[0]
    live.switch(dataclasses.replace(WIDE, idle_use=COUNTS[kind]))
    live.run(WAIT_S * 1000)
    live.switch(WIDE)
    live.run(WAKE_MS)
    return live


def collect(seeds: list[int], topology: int, jobs: int, times: tuple[int, ...]) -> dict[str, Any]:
    if len(times) != len(STAGES):
        raise ValueError("here these only number the STAGES")
    return keep.collect(seeds, topology, jobs, times, life)


def summarise(
    raw: dict[str, Any], topology: int, kinds: tuple[str, ...] = KINDS, pairs: Any = None
) -> dict[str, Any]:
    """first: the way taught first; second: the opposite one, taught second."""
    out: dict[str, Any] = {"topology": topology, "usable": bool(raw["usable"])}
    if not out["usable"]:
        return out
    boot, got = order.exp1.boot, keep.through(raw, len(kinds))
    all_ran = {}
    for i, kind in enumerate(kinds):
        for k, when in enumerate(STAGES):
            for w, way in enumerate(("first", "second")):
                ran = sum(got["relay"][a, :, i, k, a ^ w] for a in range(2)) / 2
                all_ran[way, kind, when] = ran
                out[f"{way}_{kind}_{when}"] = boot(ran)
                x = [raw["about"][a, :, i, k, 1 + (a ^ w)].mean() for a in range(2)]
                out[f"{way}_w_{kind}_{when}"] = round(float(np.mean(x)), 3)
            inside = raw["about"][:2, :, i, k, 3].mean()
            out[f"inside_w_{kind}_{when}"] = round(float(inside), 3)
    for name, (way, when, more, less) in (pairs or PAIRS).items():
        out[name] = boot(all_ran[way, more, when] - all_ran[way, less, when])
    return out


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The lines of the plan."""
    out = keep.means(rows, PAIRS, LEVEL)
    strengths = [k for k in COUNTS if k != "c0"]
    holds = [k for k in strengths if out[f"hold_{k}"][1] > 0]
    costs = [k for k in strengths if out[f"cost_{k}"][2] < 0]
    free = [k for k in holds if out[f"cost_{k}"][1] > -FREE]
    answer = "both" if free else "trade" if set(strengths) == set(holds) == set(costs) else "open"
    out["verdict"] = {"holds": holds, "costs": costs, "free": free, "answer": answer}
    return out


def main() -> None:
    config = {"times_s": range(len(STAGES)), "stages": STAGES, "kinds": KINDS, "counts": COUNTS}
    config |= {"level": LEVEL, "wait_s": WAIT_S, "silent_s": SILENT_S}
    keep.run("over.py", __doc__, FIRST, [1808, 1812], config, collect, summarise, over_wirings)


if __name__ == "__main__":
    main()
