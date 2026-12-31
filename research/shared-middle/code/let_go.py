"""Small try, second step of changed.py: a set whose target stopped coming lets go of it.

    python research/shared-middle/code/let_go.py --out DIR --topology 1440

Teaching, change and reading are those of changed.py. A miss is counted only at a set's own cue:
the two stimuli of its birth came again, it rang, and then something else than its target came.
A hit clears the count. After ``misses`` in a row:

  move    the connections to the old target go, and the set passes on to what came now
  reborn  the set is emptied and its units are idle again; the next time nothing rings at that
          cue, a new set is recruited there, by the rule of once.py

Same wirings and seeds as experiment 3: a search, not evidence.
"""

from __future__ import annotations

from typing import Any

import changed

# isort: split
import made
import numpy as np
import once
import pairs

KINDS = ("move", "reborn")
PLAIN = once.Once.__bases__[0]
pairs.CODE += """
void sim_cut(Sim *s, int from, int to) { /* a new connection goes; it may be made again later */
    int e = s->pair[from * s->n + to];
    if (e >= s->old) s->w[e] = s->w0[e] = 0;
}
"""


class LetGo(once.Once):
    how: str = "move"  # "keep" never lets go: the rule of once.py

    def __post_init__(self) -> None:
        super().__post_init__()
        self.target: dict[int, int] = {}  # by the set's first unit
        self.missed: dict[int, int] = {}
        self.cues: list[np.ndarray] = []  # the sets that rang at their own cue at the last stimulus
        self.log: list[tuple[int, int]] = []  # when a set let go, and which

    def came_in(self, t: int, poked: list[int]) -> None:
        place = min(poked)
        in_time = self.before is not None and t - self.before[0] <= self.rule.wait_ms
        last = self.before[2][0] if in_time else None
        moved = []
        if in_time and self.new is not None:
            self.target[int(self.new[0])] = place
        for cue in self.cues if in_time else []:
            if (k := int(cue[0])) not in self.target:
                continue
            self.missed[k] = 0 if self.target[k] == place else self.missed.get(k, 0) + 1
            if self.missed[k] >= changed.MISSES and self.how != "keep":
                self.missed[k] = 0
                self.log.append((t, k))
                moved += [cue] if self.let_go(cue, place) else []
        # what follows is Once.came_in, with the set that moves passing on as a newborn one does
        self.new = None
        if moved:
            self.rang = np.concatenate(moved + ([] if self.rang is None else [self.rang]))
        PLAIN.came_in(self, t, poked)
        fired, here = self.live.counts > 0, (last, poked[0])
        rang = [s for s in self.sets if fired[s].sum() >= self.rule.rings]
        whence = {int(s[0]): w for s, w in zip(self.sets, self.whence, strict=True)}
        self.cues = [s for s in rang if whence[int(s[0])] == here and s is not self.new]
        self.cues += [] if self.new is None else [self.new]
        self.rang = self.new

    def let_go(self, cue: np.ndarray, place: int) -> bool:
        old, live = self.target.pop(int(cue[0])), self.live
        if self.how == "move":
            for a in cue:
                for b in changed.base.zone(old):
                    live.lib.sim_cut(live.ptr, int(a), int(b))
            self.target[int(cue[0])] = place
            return True
        at = next(i for i, s in enumerate(self.sets) if s[0] == cue[0])
        del self.sets[at], self.whence[at]
        for u in cue:
            live.lib.sim_empty(live.ptr, int(u))
        self.free[cue] = True
        return False


def life(args: tuple[Any, ...]) -> tuple[np.ndarray, np.ndarray]:
    LetGo.how = args[1][0]
    seed, (_, pair), topology, owner, at = args
    return changed.life((seed, ("once", pair), topology, owner, at))


made.life, pairs.Sets = life, LetGo
made.KINDS, made.JOBS = KINDS, [(k, p) for k in KINDS for p in made.two.PAIRS]

if __name__ == "__main__":
    made.main()
