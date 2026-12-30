"""A field holds one order and has taken in the opposite one. Left alone again, does its own
firing keep both, or does one of them win?

    python research/replay-consolidation/code/after.py --out DIR --topology 9501
    python research/replay-consolidation/code/after.py --out DIR --check       # from raw
    python research/replay-consolidation/code/after.py --out DIR --across ROOT # all wirings
    ... --across ROOT --rerun   # run every wiring of ROOT again (into DIR), then combine those

As give.py up to the 80 rounds of the opposite order ("taught"). Then
  quiet        nothing fires for SILENT_S
  alone        the field lives by itself for another 20 minutes, its firing counting as before
  alone_quiet  ... and only then nothing fires for SILENT_S
  still        nothing fires for as long as all of that takes
Lines: ../notes/exp5_plan_*.md.
"""

from __future__ import annotations

import dataclasses
import os
import pickle
from collections.abc import Callable
from typing import Any

import give
import keep
import numpy as np
import over
from grown import WIDE
from keep import TAUGHT, order, relay

FIRST, NEEDED = 9501, 48
KINDS = ("c0", "f10")  # the small try had c10 of give.py too, and no "still"
STAGES = ("taught", "quiet", "alone", "alone_quiet", "still")
LEVEL, SAME = 1 - 0.05 / 5, 0.05
# name -> what is read, and which (kind, stage) minus which
PAIRS = {
    "first_kept": ("first", ("f10", "alone_quiet"), ("f10", "quiet")),
    "second_kept": ("second", ("f10", "alone_quiet"), ("f10", "quiet")),
    "first_lives": ("first", ("f10", "alone_quiet"), ("f10", "still")),
    "second_lives": ("second", ("f10", "alone_quiet"), ("f10", "still")),
    "second_counts": ("second", ("f10", "alone_quiet"), ("c0", "alone_quiet")),
}
MORE_MS = over.CYCLES[-1] * order.EVERY_MS + order.REST_MS


def aside(then: Callable[[], Any]) -> Any:
    """What `then` returns, done in a copy of this process, so the field here stays as it is."""
    r, w = os.pipe()
    pid = os.fork()
    if pid == 0:
        try:
            with os.fdopen(w, "wb") as f:
                pickle.dump(then(), f)
        finally:
            os._exit(0)
    os.close(w)
    with os.fdopen(r, "rb") as f:
        got = pickle.load(f)  # EOFError if the copy failed
    os.waitpid(pid, 0)
    return got


def life(args: tuple[Any, ...]) -> tuple[np.ndarray, np.ndarray]:
    seed, arm, topology, owner, physics, who, _ = args
    about = np.zeros((len(KINDS), len(STAGES), 5), np.float32)
    rows = [np.zeros((0, 6), np.int64)]
    if arm not in TAUGHT:
        return rows[0], about
    give.install()
    second = TAUGHT[1 - TAUGHT.index(arm)]
    wait, silent = over.WAIT_S * 1000, over.SILENT_S * 1000

    def look(live: Any) -> tuple[np.ndarray, np.ndarray]:
        seen = keep.learned(live, topology, physics)
        return keep.read(seed, topology, physics, owner, who, *seen)

    def quiet(live: Any, ms: int = silent) -> tuple[np.ndarray, np.ndarray]:
        keep.hear(live, np.zeros(0), np.zeros(0, np.int32), ms)
        return look(live)

    for i, kind in enumerate(KINDS):
        live = give.lived(
            seed, arm, topology, physics, kind, MORE_MS + wait + over.WAKE_MS + silent
        )
        for pokes in relay.cycles(second, seed, over.CYCLES[-1]):
            live.inject(pokes)
            live.run(order.EVERY_MS)
        live.run(order.REST_MS)
        seen = {"taught": look(live), "quiet": aside(lambda live=live: quiet(live))}
        seen["still"] = aside(lambda live=live: quiet(live, wait + over.WAKE_MS + silent))
        live.switch(dataclasses.replace(WIDE, idle_use=give.COUNTS[kind]))
        live.run(wait)
        live.switch(WIDE)
        live.run(over.WAKE_MS)
        seen |= {"alone": look(live), "alone_quiet": quiet(live)}
        for k, stage in enumerate(STAGES):
            got, about[i, k] = seen[stage]
            rows.append(np.insert(got, [0, 0], [i, k], 1))
    return np.concatenate(rows), about


def collect(seeds: list[int], topology: int, jobs: int, times: tuple[int, ...]) -> dict[str, Any]:
    if len(times) != len(STAGES):
        raise ValueError("here these only number the STAGES")
    return keep.collect(seeds, topology, jobs, times, life)


def summarise(raw: dict[str, Any], topology: int) -> dict[str, Any]:
    """first, second: as over.py; lesser: the weaker of the two in each life."""
    out: dict[str, Any] = {"topology": topology, "usable": bool(raw["usable"])}
    if not out["usable"]:
        return out
    boot, got, ran = order.exp1.boot, keep.through(raw, len(KINDS)), {}
    for i, kind in enumerate(KINDS):
        for k, when in enumerate(STAGES):
            ways = [np.stack([got["relay"][a, :, i, k, a ^ w] for a in range(2)]) for w in (0, 1)]
            both = {"first": ways[0], "second": ways[1], "lesser": np.minimum(*ways)}
            for name, x in both.items():
                ran[name, kind, when] = x.mean(0)
                out[f"{name}_{kind}_{when}"] = boot(x.mean(0))
    for name, (way, more, less) in PAIRS.items():
        out[name] = boot(ran[way, *more] - ran[way, *less])
    return out


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The lines of the plan."""
    out = keep.means(rows, PAIRS, LEVEL)
    kept = {k: out[f"{k}_kept"][1] > -SAME for k in ("first", "second")}
    fell = {k: out[f"{k}_kept"][2] < 0 and not kept[k] for k in kept}
    lives = {k: out[f"{k}_lives"][1] > 0 for k in kept}
    if all(kept.values()) and all(lives.values()):
        answer = "both"
    elif sum(fell.values()) == sum(kept.values()) == 1:
        answer = "one"
    else:
        answer = "neither" if all(fell.values()) else "open"
    counts = out["second_counts"][1] > 0
    out["verdict"] = {
        "kept": kept,
        "fell": fell,
        "lives": lives,
        "counts": counts,
        "answer": answer,
    }
    return out


def main() -> None:
    config = {"times_s": range(len(STAGES)), "stages": STAGES, "kinds": KINDS}
    config |= {"wait_s": over.WAIT_S, "silent_s": over.SILENT_S, "level": LEVEL}
    told = collect, summarise, over_wirings, NEEDED
    keep.run("after.py", __doc__, FIRST, [1816, 1820], config, *told)


if __name__ == "__main__":
    main()
