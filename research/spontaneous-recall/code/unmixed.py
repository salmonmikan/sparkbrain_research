"""Do two orders come up unmixed more often when only the stimulus makes connections grow?

    python research/spontaneous-recall/code/unmixed.py --out DIR --topology 9840
    python research/spontaneous-recall/code/unmixed.py --out DIR --check       # from raw
    python research/spontaneous-recall/code/unmixed.py --out DIR --across ROOT # all wirings

Experiment 2 again (two orders taught at once, then 60 s without input, read in a fresh field
without learning) with two growth rules of assembly-chain experiment 13 (felt.py): "none" grows a
connection for every pair that fires in turn, as before; "two" only where the later unit had input
from two receptors right after the signal "something came in".
A field is "clean" when both orders come up by themselves and neither is mixed with the other.
Lines: ../notes/exp8_plan_20261231.md.
"""

from __future__ import annotations

import sys
from typing import Any

import cue
import felt  # cue puts assembly-chain on the path
import late
import numpy as np
from late import PHYSICS, SETTLE_MS, UP, amount, grow, grown, order, two, two_recall

FIRST, NEEDED, SEEDS = 9840, 100, (2100, 2104)
WAIT_MS = 0
MODES = ("none", "two")
ABOUT = ("hz", "_", "on_path", "links")
ARMS = [(p, m) for p in two.PAIRS for m in MODES]


def teach(seed: int, arm: str, mode: str, topology: int, places: Any) -> tuple[Any, np.ndarray]:
    """Old weights and new links one second after the teaching."""
    felt.Gate.install()
    growth, cause = felt.RULES[mode]
    ref = order.Field(PHYSICS, 0, 1, topology)
    slots = two_recall.cycles(arm, seed, places)
    total = order.TRAIN_SETTLE_MS + len(slots) * order.EVERY_MS + order.REST_MS
    mech = order.UsePlasticity(grown.WIDE)
    live = order.FastLive(PHYSICS, 1_000_000 + seed, mech, total, topology)
    grow.use(live, ref.src, ref.dst, ref.w, growth, seed, PHYSICS.width)
    felt.Gate.use(live, cause, seed)
    live.run(order.TRAIN_SETTLE_MS)
    for pokes in slots:
        live.inject(pokes)
        live.run(order.EVERY_MS)
    live.run(order.REST_MS)
    links = zip(ref.src, ref.dst, ref.w, strict=True)
    keys = sorted((int(s), int(t)) for s, t, w in links if w > 0)
    old = dict(zip(keys, live._get()[0][: len(keys)].copy(), strict=True))
    return old, grow.born(live).copy()


def life(args: tuple[Any, ...]) -> tuple[Any, ...]:
    """As late.life. "on_path": the share of the new links that run along a taught order."""
    seed, (arm, mode), topology, owner, who, at, quiet, _ = args
    places = {p: range(s, s + two.SIZE) for p, s in at.items()}
    groups = [np.flatnonzero(owner == j) for j in who]
    old, new = teach(seed, arm, mode, topology, places)
    f = cue.held(topology, 7_000_000 + seed, SETTLE_MS + quiet, old, new)
    link = cue.links(f, groups)
    free, high = cue.free(f, groups, quiet)
    along = float(two_recall.on_path(new, arm, places).mean()) if len(new) else 0.0
    return free, [*high, along, len(new)], link


def summarise(
    raw: dict[str, Any], topology: int, modes: tuple[str, ...], names: tuple[str, ...]
) -> dict[str, Any]:
    """late.summarise, and: "both" orders of a field come up; a "mixed" order comes up."""
    out = late.summarise(raw, topology, modes, names)
    if out["usable"]:
        arms = [(p, m) for p in two.PAIRS for m in modes]
        own, mixed = late.per_minute(raw, arms)
        for mode in modes:
            x = [arms.index((p, mode)) for p in two.PAIRS]
            out[f"both_{mode}"] = round(float((own[x] >= UP).all(-1).mean()), 4)
            out[f"mixed_{mode}"] = round(float((mixed[x] >= UP).mean()), 4)
    return out


# ---------------------------------------------------------------- the lines of the plan

JUDGED = ("clean", "up")  # "two" against "none"
LEVEL, LITTLE = 1 - 0.05 / len(JUDGED), 0.05


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Mean over wirings with a t interval, and the answer."""

    def col(k: str) -> np.ndarray:
        return np.array([r[k] for r in rows], float)

    skip = ("topology", "usable", "at", "place_assembly", "runaway")
    out: dict[str, Any] = {"wirings": len(rows), "runaway": int(col("runaway").sum())}
    out |= {k: amount.interval(col(k), LEVEL) for k in rows[0] if k not in skip}
    for k in ("clean", "both", "up", "mixed", "own"):
        out[f"{k}_two_over_none"] = amount.interval(col(f"{k}_two") - col(f"{k}_none"), LEVEL)
    verdict = {}
    for k in JUDGED:
        _, low, high = out[f"{k}_two_over_none"]
        verdict[k] = "more" if low > 0 else "no_more" if high < LITTLE else "open"
    half = bool(out["clean_two"][1] > 0.5)
    return out | {"verdict": verdict, "answer": verdict["clean"], "in_half_the_fields": half}


if __name__ == "__main__":
    late.main(sys.modules[__name__])
