"""Small try, third step of changed.py: the changed orders are taught longer than the first.

    TIMES=2 python research/shared-middle/code/longer.py --out DIR --topology 1440

``none`` and ``once`` as in changed.py, ``move`` as in let_go.py. Is it time that is missing?
TIMES (default 2) says how many times as long.

Same wirings and seeds as experiment 3: a search, not evidence.
"""

from __future__ import annotations

import os
from typing import Any

import changed

# isort: split
import let_go
import made
import numpy as np

KINDS = ("none", "once", "move")
changed.LONG[0] = int(os.environ.get("TIMES", "2"))


def life(args: tuple[Any, ...]) -> tuple[np.ndarray, np.ndarray]:
    seed, (kind, pair), topology, owner, at = args
    let_go.LetGo.how = {"once": "keep"}.get(kind, "move")
    kind = "none" if kind == "none" else "once"
    return changed.life((seed, (kind, pair), topology, owner, at))


made.life = life
made.KINDS, made.JOBS = KINDS, [(k, p) for k in KINDS for p in made.two.PAIRS]

if __name__ == "__main__":
    made.main()
