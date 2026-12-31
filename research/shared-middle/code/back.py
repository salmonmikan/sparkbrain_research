"""Small try after experiment 5: the continuation changes, and later changes back.

    python research/shared-middle/code/back.py --out DIR --topology 1440

The first orders, the changed ones four times as long (experiment 5), and then the first orders
again, all with the rule that lets go (let_go.py). "own" is the end of the first orders: a lead
above zero follows what is taught last.

  back1  the first orders come back for as long as they were taught at first
  back4  four times as long

Same wirings and seeds as experiment 3: a search, not evidence.
"""

from __future__ import annotations

from typing import Any

import base

# isort: split
import changed
import let_go
import made
import numpy as np
import pairs

KINDS, AWAY = ("back1", "back4"), 4
BACK = [1]


def teach(seed: int, topology: int, taught: list[Any], rule: Any, placed: Any = None) -> Any:
    first = [taught[int(np.argmax(base.turns(seed) == k))] for k in (0, 1)]
    after = [changed._later[k] for i in range(AWAY) for k in base.turns(seed + 500 + 1000 * i)]
    back = [first[k] for i in range(BACK[0]) for k in base.turns(seed + 9500 + 1000 * i)]
    return changed._teach(seed, topology, taught + after + back, rule, placed)


def life(args: tuple[Any, ...]) -> tuple[np.ndarray, np.ndarray]:
    seed, (kind, pair), *rest = args
    BACK[0], let_go.LetGo.how = int(kind[-1]), "move"
    return changed.life((seed, ("once", pair), *rest))


made.life, pairs.teach = life, teach
made.KINDS, made.JOBS = KINDS, [(k, p) for k in KINDS for p in made.two.PAIRS]

if __name__ == "__main__":
    made.main()
