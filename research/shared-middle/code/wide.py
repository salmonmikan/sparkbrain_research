"""Second small try after experiment 3: is it how many units a recruited set passes on to?

    python research/shared-middle/code/wide.py --out DIR --topology 1440

The rule of pairs.py reaches the four receptors poked next and the units that hear two or more of
them, about 7 units; given.py reached all 32 in the columns of the end. Same wirings, seeds and
teaching as made.py and halves.py:

  thin   the cells of "placed", but passing on only to those ~7 units of their own end
  zone   the rule of pairs.py, passing on to all 32 units in the columns poked next
  fired  the rule of pairs.py, passing on to every unit that fired within ``hear_ms`` of the poke

"zone" and "fired" use what is poked now, not the names of places or orders. Looked at on wirings
that experiment 3 has already used: a search for the cause, not evidence.
"""

from __future__ import annotations

from typing import Any

import base  # first: it puts the shared code on the path

# isort: split
import made
import numpy as np
import pairs

KINDS = ("thin", "zone", "fired")


class Wide(pairs.Sets):
    mode = ""

    def place(self, rows: np.ndarray) -> None:
        keep = rows[:, 0] < base.two.WIDTH  # every ear
        for u in np.unique(rows[~keep, 0]):
            mine = rows[:, 0] == u
            end = int(rows[mine, 1].min())
            near = super().reach(list(range(end, end + base.two.SIZE)), keep)
            keep |= mine & near[rows[:, 1].astype(int)]
        super().place(rows[keep])

    def reach(self, poked: list[int], fired: np.ndarray) -> np.ndarray:
        if self.mode == "fired":
            return fired
        reached = np.zeros(base.PHYSICS.n_units, bool)
        reached[base.zone(min(poked))] = True
        return reached


def life(args: tuple[Any, ...]) -> tuple[np.ndarray, np.ndarray]:
    seed, (kind, pair), topology, owner, at = args
    Wide.mode = kind
    return _life((seed, ("placed" if kind == "thin" else "pair", pair), topology, owner, at))


_life = made.life
made.life, pairs.Sets = life, Wide
made.KINDS, made.JOBS = KINDS, [(k, p) for k in KINDS for p in made.two.PAIRS]

if __name__ == "__main__":
    made.main()
