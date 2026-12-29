"""Half an hour with something new all the time: does the number of born units settle, does
the field stay calm, and what is still remembered at the end?"""

from __future__ import annotations

from typing import Any

import numpy as np
from grow import UseRule
from life import FEW, Birth, Life, Pair, recall, told_apart

EPOCH_MS = 30_000  # a new pair every 30 s
SHARE_NEW = 0.3


def through(
    seed: int, birth: Birth, rule: UseRule, topology: int = 41, minutes: int = 30,
    make: Any = Life, watch: Any = None,
) -> tuple[Any, list[Pair], list[Pair]]:  # fmt: skip
    """The life at its end, the three old pairs and the new ones in order. ``watch`` is called
    with (epochs so far, life, old, new) after each epoch; it must not change the life."""
    from run import give

    rng = np.random.default_rng([seed, 8])
    halves = rng.permutation(16).reshape(2, 8)

    def pair() -> Pair:
        cue, rest = (tuple(sorted(rng.choice(h, FEW, replace=False).tolist())) for h in halves)
        return cue, rest

    epochs = minutes * 60_000 // EPOCH_MS
    old, new = [pair() for _ in range(3)], [pair() for _ in range(epochs)]
    life = make(seed, birth, rule, 3000 + epochs * EPOCH_MS, topology)
    life.run(3000)
    for k in range(epochs):
        end = 3000 + (k + 1) * EPOCH_MS
        while life.g.t < end - 1700:
            fresh = rng.random() < SHARE_NEW
            i = int(rng.integers(3))
            give(life, new[k] if fresh else old[i], f"new{k}" if fresh else f"old{i}")
            life.run(int(rng.integers(900, 1500)))
        life.run(end - life.g.t)
        if watch is not None:
            watch(k + 1, life, old, new)
    return life, old, new


def live_long(
    seed: int, birth: Birth, rule: UseRule, topology: int = 41, minutes: int = 30
) -> dict[str, Any]:
    from run import seconds

    life, old, new = through(seed, birth, rule, topology, minutes)
    asked = old + new
    hits = recall(life.g, [p[0] for p in asked], 12, seed + 10**6)
    n = len(asked)
    return {
        "alive": life.alive,
        "births": [[s.t, s.label, s.died, len(s.fired)] for s in life.sparks],
        "hz": seconds(life.rate),
        "old": told_apart(hits, asked, (0, 1, 2)),
        "last": told_apart(hits, asked, tuple(range(n - 3, n))),
        "first": told_apart(hits, asked, (3, 4, 5)),
    }
