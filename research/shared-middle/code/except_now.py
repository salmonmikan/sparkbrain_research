"""Small try after experiment 6: now and then something else follows, though nothing has changed.

    python research/shared-middle/code/except_now.py --out DIR --topology 1440

The first orders are taught as in experiment 4. Then they go on four times as long (part 1), and
then the changed ones, four times as long (part 2). In both parts, at random, the wrong one of the
two continuations follows the same start and middle. "own" is the end of the first orders: a lead
above zero is right after part 1, below zero after part 2.

  move   the rule of experiment 5 (3 misses in a row, and a set lets go), no exceptions
  movex  the same with 20 % exceptions
  movey  the same with 40 %
  keep   never lets go, no exceptions
  keepx  never lets go, 20 %

Same wirings and seeds as experiment 3: a search, not evidence.
"""

from __future__ import annotations

from typing import Any

import base

# isort: split
import amount
import changed
import made
import numpy as np
import often

SHARE = {"move": 0.0, "movex": 0.2, "movey": 0.4, "keep": 0.0, "keepx": 0.2}
PARTS = (1, 2)
MIXED = [0.0]  # the share of exceptions in the life being taught


def lessons(seed: int, taught: list[Any], changes: int) -> list[Any]:
    """What is taught, in order. Which turns are exceptions does not depend on their share."""
    first = [taught[int(np.argmax(base.turns(seed) == k))] for k in (0, 1)]
    wrong = {0: 1, 1: 0}
    both = (first, changed._later)  # the k-th of either starts at the same place
    draw = np.random.default_rng(6_000_000 + seed)
    out = list(taught)
    for n in range(changes):
        for i in range(often.TIMES):
            turns = base.turns(seed + 500 + 9000 * (1 - n) + 1000 * i)
            odd = draw.random(len(turns)) < MIXED[0]
            out += [both[wrong[n] if o else n][k] for k, o in zip(turns, odd, strict=True)]
    return out


def life(args: tuple[Any, ...]) -> list[tuple[np.ndarray, np.ndarray]]:
    seed, (kind, pair), *rest = args
    MIXED[0], how = SHARE[kind], kind.rstrip("xy")
    often.READ = {**often.READ, how: often.READ[kind]}  # often.life looks its rule up there
    return _life((seed, (how, pair), *rest))


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {"wirings": len(rows)}
    for k, v in rows[0].items():
        if isinstance(v, list):
            out[k] = amount.interval(np.array([r[k][0] for r in rows], float), 0.95)
    for k in made.KINDS:
        out[f"below_zero_{k}"] = sum(r[f"lead_both_{k}"][0] < 0 for r in rows)
    return out | {"verdict": {}}


_life = often.life
often.READ = {k: PARTS for k in SHARE}
made.life = often.life = life
often.lessons, often.CHANGES, made.over_wirings = lessons, len(PARTS), over_wirings
made.KINDS = tuple(f"{k}{n}" for k in SHARE for n in PARTS)
made.JOBS, made.JUDGED = [(k, p) for k in made.KINDS for p in made.two.PAIRS], ()

if __name__ == "__main__":
    made.main()
