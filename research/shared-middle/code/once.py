"""Third small try after experiment 3: a set passes on once, to what comes right after its birth.

    python research/shared-middle/code/once.py --out DIR --topology 1440

"out" of halves.py did nearly as well as the hand-placed cells: there a set got, at once, all 32
units in the columns of its own end from someone who knows the orders. Here nobody has to know. The
set recruited at one stimulus passes on to the 32 units in the columns of the next stimulus, if
that comes within ``wait_ms``, and never again.

  once  the ears hear the stimulus before and the present one, as "pair"
  same  the ears hear the present one only, twice as strongly, as "now"

Same wirings, seeds and teaching as made.py. Looked at on wirings that experiment 3 has already
used: a search for a rule, not evidence.
"""

from __future__ import annotations

from typing import Any

import base  # first: it puts the shared code on the path

# isort: split
import made
import numpy as np
import pairs

KINDS = ("once", "same")


class Once(pairs.Sets):
    new: Any = None  # the set recruited at this stimulus

    def reach(self, poked: list[int], fired: np.ndarray) -> np.ndarray:
        reached = np.zeros(base.PHYSICS.n_units, bool)
        reached[base.zone(min(poked))] = True
        return reached

    def recruit(self, now: list[int], old: list[int], gap: int) -> None:
        n = len(self.sets)
        super().recruit(now, old, gap)
        if len(self.sets) > n:
            self.new = self.sets[-1]

    def came_in(self, t: int, poked: list[int]) -> None:
        self.new = None
        super().came_in(t, poked)
        self.rang = self.new


def life(args: tuple[Any, ...]) -> tuple[np.ndarray, np.ndarray]:
    seed, (kind, pair), topology, owner, at = args
    return _life((seed, ("now" if kind == "same" else "pair", pair), topology, owner, at))


_life = made.life
made.life, pairs.Sets = life, Once
made.KINDS, made.JOBS = KINDS, [(k, p) for k in KINDS for p in made.two.PAIRS]

if __name__ == "__main__":
    made.main()
