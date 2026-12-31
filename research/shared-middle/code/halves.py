"""Small try after experiment 3: which half of the recruiting is missing, hearing or passing on?

    python research/shared-middle/code/halves.py --out DIR --topology 1440

The same wirings, seeds and teaching as made.py, so that its saved "pair" and "placed" can stand
beside these. One thing at a time is done by someone who knows the orders:

  out   sets are recruited by the rule of pairs.py; one recruited on start -> middle also gets, at
        once, the connections to its own end that given.py would have placed
  ears  the two sets hear by hand from the beginning (as "placed"); whom they reach is left to the
        rule, and nothing is recruited
  two   the rule of pairs.py, but only on start -> middle, and once for each way

Looked at on wirings that experiment 3 has already used: a search for the cause, not evidence.
"""

from __future__ import annotations

from typing import Any

import base  # first: it puts the shared code on the path

# isort: split
import given
import made
import numpy as np
import order
import pairs

KINDS = ("out", "ears", "two")


class Half(pairs.Sets):
    mode = ""
    ways: Any = ()
    at: dict[str, int] = {}
    rows: Any = None

    def __post_init__(self) -> None:
        super().__post_init__()
        if self.mode == "ears":
            self.place(self.rows[self.rows[:, 0] < base.two.WIDTH])

    def recruit(self, now: list[int], old: list[int], gap: int) -> None:
        mine = [
            w for w in self.ways if (self.at[w[0]], self.at[w[1]]) == (min(old), min(now))
        ]  # the way whose start and middle these are, if any
        n = len(self.sets)
        had = old[0] in [before for before, _ in self.whence]
        if self.mode == "ears" or (self.mode == "two" and (not mine or had)):
            return
        super().recruit(now, old, gap)
        if self.mode == "out" and mine and len(self.sets) > n:
            for u in self.sets[-1]:
                for v in base.zone(self.at[mine[0][-1]]):
                    self.tie(u, v, given.OUT, base.GAP - given.NEAR_MS)


def life(args: tuple[Any, ...]) -> tuple[np.ndarray, np.ndarray]:
    seed, (kind, pair), topology, owner, at = args
    ways = base.orders("shared", pair)
    idle = given.idle_cells(order.Field(base.PHYSICS, 0, 1, topology), at)
    drawn = np.random.default_rng(6_000_000 + seed).permutation(idle)[:16]  # as in made.life
    Half.mode, Half.ways, Half.at = kind, ways, at
    Half.rows = given.wires("pair", drawn.reshape(2, -1), ways, at)
    return _life((seed, ("pair", pair), topology, owner, at))


_life = made.life
made.life, pairs.Sets = life, Half
made.KINDS, made.JOBS = KINDS, [(k, p) for k in KINDS for p in made.two.PAIRS]

if __name__ == "__main__":
    made.main()
