"""Small try after experiment 4: what follows the shared middle changes. Do the sets learn anew?

    python research/shared-middle/code/changed.py --out DIR --topology 1440

A -> M -> B and C -> M -> D are taught as before, and then, just as long, A -> M -> D and
C -> M -> B. Read as in made.py with the *first* orders as "own", so a field that has learned the
change has a lead below zero.

  none    nothing is added
  once    once.py: a set passes on once, right after its birth, and never again
  again   as once, but a set that rang while something else than its target came next ``misses``
          times in a row passes on to that too
  placed  the cells of given.py for the first orders, put in before the teaching

Same wirings and seeds as experiment 3: a search, not evidence.
"""

from __future__ import annotations

from typing import Any

import base  # noqa: F401 (first: it puts the shared code on the path)

# isort: split
import made
import numpy as np
import once
import pairs

KINDS = ("none", "once", "again", "placed")
MISSES = 3
LONG = [1]  # the changed orders are taught so many times as long as the first ones
_teach, _life = pairs.teach, once._life
_later: list[Any] = []  # the changed orders of the life being taught


class Again(once.Once):
    again: bool = False
    rung: Any = None  # number and moment of the set that fired most at the last stimulus

    def __post_init__(self) -> None:
        super().__post_init__()
        self.target: dict[int, int] = {}
        self.missed: dict[int, int] = {}

    def came_in(self, t: int, poked: list[int]) -> None:
        place = min(poked)
        in_time = self.before is not None and t - self.before[0] <= self.rule.wait_ms
        if in_time and self.new is not None:
            self.target[len(self.sets) - 1] = place
        elif in_time and self.rung is not None and self.rung in self.target and Again.again:
            k = self.rung
            self.missed[k] = 0 if self.target[k] == place else self.missed.get(k, 0) + 1
            if self.missed[k] >= MISSES:
                self.rang, self.target[k], self.missed[k] = self.sets[k], place, 0
        super().came_in(t, poked)
        fired = self.live.counts > 0
        rang = [int(fired[s].sum()) for s in self.sets]
        clear = bool(rang) and max(rang) >= self.rule.rings
        self.rung = int(np.argmax(rang)) if clear else None


def teach(seed: int, topology: int, taught: list[Any], rule: Any, placed: Any = None) -> Any:
    after = [_later[k] for i in range(LONG[0]) for k in base.turns(seed + 500 + 1000 * i)]
    return _teach(seed, topology, taught + after, rule, placed)


def life(args: tuple[Any, ...]) -> tuple[np.ndarray, np.ndarray]:
    seed, (kind, pair), topology, owner, at = args
    other = next(p for p in made.two.PAIRS if p != pair)
    _later[:] = [base.stroke("".join(w), at) for w in base.orders("shared", other)]
    Again.again = kind == "again"
    kind = {"once": "pair", "again": "pair"}.get(kind, kind)
    return _life((seed, (kind, pair), topology, owner, at))


made.life, pairs.Sets, pairs.teach = life, Again, teach
made.KINDS, made.JOBS = KINDS, [(k, p) for k in KINDS for p in made.two.PAIRS]

if __name__ == "__main__":
    made.main()
