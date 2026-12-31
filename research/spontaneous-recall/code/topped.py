"""If the connections missing on the way are put in by hand, do two orders come up unmixed?

    python research/spontaneous-recall/code/topped.py --out DIR --topology 10300
    python research/spontaneous-recall/code/topped.py --out DIR --check       # from raw
    python research/spontaneous-recall/code/topped.py --out DIR --across ROOT # all wirings

Taught and read as the rule "two" of experiment 8 (unmixed.py). Between the teaching and the 60 s
without input, connections are put in by hand along both taught orders, as fill.py of
assembly-chain experiment 15 does, never changing what a unit gets in all:

  learned    nothing is put in
  filled     every unit of the next Assembly is topped up from the Assembly before
  elsewhere  as many into the same units, from units outside the six places
  backward   as "filled", but every place is topped up from the place *after* it
  little     as "filled", only up to a quarter of the amount (for reference)
  bare       as "filled", in the field before any teaching (for reference)

Whoever puts them in knows the orders and the Assemblies; the field does not do this by itself.
Lines: ../notes/exp10_plan_20261231.md.
"""

from __future__ import annotations

import sys
from typing import Any

import cue
import fill  # cue puts assembly-chain on the path
import late
import numpy as np
import unmixed
from late import PHYSICS, SETTLE_MS, amount, grow, order, two

FIRST, NEEDED, SEEDS = 10300, 40, (2300, 2304)
WAIT_MS = 0
MODES = ("learned", "filled", "elsewhere", "backward", "little", "bare")
LITTLE = fill.GOAL / 4
ABOUT = ("hz", "_", "put", "links")
ARMS = [(p, m) for p in two.PAIRS for m in MODES]
summarise = unmixed.summarise


def top_up(
    kind: str, old: dict[Any, float], new: np.ndarray, paths: list[list[np.ndarray]], rng: Any
) -> tuple[dict[Any, float], np.ndarray, int]:
    """fill.change for several paths at once. ``paths``: the Assemblies of each taught order."""
    if kind == "learned":
        return old, new, 0
    have = fill.links(old, new)
    units = np.unique(have[:, 0]).astype(int)
    inside = np.concatenate([g for path in paths for g in path])
    pool = np.setdiff1d(units, inside) if kind == "elsewhere" else ()
    weight, goal = grow.Growth().weight, LITTLE if kind == "little" else fill.GOAL
    if kind == "backward":
        paths = [path[::-1] for path in paths]
    put = [x for p in paths for x in fill.missing(have, p, goal, weight, rng, pool)]
    if not put:
        return old, new, 0
    kept, more = fill.make_room(have, put)
    n = len(old)
    more = np.column_stack([more, grow.delays(more[:, :2], PHYSICS.width)])
    grown = np.column_stack([kept[n:], new[:, 3]]) if len(new) else np.zeros((0, 4))
    return dict(zip(old, kept[:n, 2], strict=True)), np.concatenate([grown, more]), len(put)


def life(args: tuple[Any, ...]) -> tuple[Any, ...]:
    """As unmixed.life. "put": how many connections were put in; "links": how many had grown."""
    seed, (arm, kind), topology, owner, who, at, quiet, _ = args
    places = {p: range(s, s + two.SIZE) for p, s in at.items()}
    groups = [np.flatnonzero(owner == j) for j in who]
    if kind == "bare":
        ref = order.Field(PHYSICS, 0, 1, topology)
        ends = zip(ref.src, ref.dst, ref.w, strict=True)
        old, new = {(int(s), int(t)): float(w) for s, t, w in ends if w > 0}, np.zeros((0, 4))
    else:
        old, new = unmixed.teach(seed, arm, "two", topology, places)
    paths = [[groups[two.NAMES.index(p)] for p in o] for o in two.orders("separate", arm)]
    rng = np.random.default_rng([8_000_000 + seed, two.PAIRS.index(arm), MODES.index(kind)])
    weights, more, put = top_up(kind, old, new, paths, rng)
    f = cue.held(topology, 7_000_000 + seed, SETTLE_MS + quiet, weights, more)
    link = cue.links(f, groups)
    found, high = cue.free(f, groups, quiet)
    return found, [*high, put, len(new)], link


# ---------------------------------------------------------------- the lines of the plan

AGAINST = ("learned", "elsewhere", "backward")
# "bare": does the teaching add anything?
PAIRS = {k: ("filled", k) for k in (*AGAINST, "bare")}
LEVEL, HALF = 1 - 0.05 / 5, 0.5


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Mean over wirings with a t interval. "cause": filling helps, and it matters from where;
    "bare": more or less with teaching than without; "half": are both orders unmixed in half of
    the filled fields?"""

    def col(k: str) -> np.ndarray:
        return np.array([r[k] for r in rows], float)

    skip = ("topology", "usable", "at", "place_assembly", "runaway")
    out: dict[str, Any] = {"wirings": len(rows), "runaway": int(col("runaway").sum())}
    out |= {k: amount.interval(col(k), LEVEL) for k in rows[0] if k not in skip}
    verdict = {}
    for name, (a, b) in PAIRS.items():
        for k in ("clean", "both", "up", "mixed", "own"):
            out[f"{k}_over_{name}"] = amount.interval(col(f"{k}_{a}") - col(f"{k}_{b}"), LEVEL)
        _, low, high = out[f"clean_over_{name}"]
        verdict[name] = "more" if low > 0 else "less" if high < 0 else "open"
    _, low, high = out["clean_filled"]
    verdict["cause"] = "yes" if {verdict[k] for k in AGAINST} == {"more"} else "not shown"
    verdict["half"] = "yes" if low > HALF else "no" if high < HALF else "open"
    return out | {"verdict": verdict}


if __name__ == "__main__":
    late.main(sys.modules[__name__])
