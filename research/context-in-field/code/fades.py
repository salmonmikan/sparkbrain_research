"""Experiment 7: told which scene it is, rings still lose to a table after a long absence. Why?

    python research/context-in-field/code/fades.py --out OUT --seeds 8200 8224
    python research/context-in-field/code/fades.py --out OUT --check      # recompute from raw

The life is that of experiment 5 (handed.py). A unit that listens to a ring is used in one scene
only; one of the table's is used in every scene that has the same cue and rest. So while a scene
is away, the first kind goes unused and its links fade. Every reading is taken twice, on frozen
copies with the same noise: as the field is, and with every born unit's links out put back to full
strength (``full``: nothing else is changed). ``lasts``: in that life they fade four times slower.
``loud``: the cue and the ring bring more to a unit, so it misses fewer cues.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import exp1
import exp2
import handed
import numpy as np
from exp2 import Theirs, Told, live, replace
from exp5 import quantities as before  # research/rule-reversal/code
from pool import Pool
from uneven import LateLone, LateTable


@dataclass(frozen=True)
class Arm:
    way: Any
    slower: float = 1.0  # the links out of born units fade this many times slower


LOUD = {"cue": 0.85, "scene": 0.85}
ARMS = {
    "ring_told": Arm(Told()),
    "table_told": Arm(exp2.ARMS["table_told"].table),
    "ring_loud": Arm(Told(**LOUD)),
    "ring_lasts": Arm(Told(), 4.0),
    "pool": Arm(Pool()),  # experiment 5's, which nobody tells anything
    "pool_lasts": Arm(Pool(), 4.0),
}
PLANS = {"alike": replace(handed.PLANS["alike"], arms=tuple(ARMS))}


class Twice:
    """Mixed in front of a life: every reading is taken again with nothing faded."""

    again: list[Any]

    def ask(self, scene: Any, cues: Any, gaps: Any, tries: int, seed: int, taps: int) -> Any:
        got = super().ask(scene, cues, gaps, tries, seed, taps)
        self.g, was = self.g.frozen(0, 1), self.g
        try:
            for unit, s in self.at.items():
                self.g.hit(unit, s.target)
            hits, _ = super().ask(scene, cues, gaps, tries, seed, taps)
        finally:
            self.g = was
        self.again.append([np.rint(hits[0] * tries).astype(int).tolist(), self.strength(scene)])
        return got

    def strength(self, scene: Any) -> list[float]:
        """Of the units that join one of this scene's cues to its rest (and listen to its ring, if
        there are rings): the links out of the strongest, 1 = as new, 0 = none
        of them says the whole rest."""
        now, here = self.g.state(), self.units(scene)
        ear_of = getattr(self, "ear_of", {})  # ring -> its ear, if there are rings
        its = {r for r, e in ear_of.items() if set(self.ears[e].source.tolist()) == here}
        s, out = self.scenes.index(tuple(scene)), []
        for cue, rest in self.pairs[3 * s : 3 * s + 3]:
            c, r = self.units(cue), self.units(rest)
            mine = [u for u, x in self.at.items() if set(x.target.tolist()) == r
                    and self.says(set(x.source.tolist()), c, its)]  # fmt: skip
            full = [now["w"][now["src"] == u].mean() / self.birth.push for u in mine]
            out.append(float(max(full, default=0.0)))
        return out

    @staticmethod
    def says(source: set[int], cue: set[int], its: set[int]) -> bool:
        more = source - cue
        return cue <= source and (more <= its and len(more) == 1 if its else not more)

    def units(self, places: Any) -> set[int]:
        return set(self.row[list(places)].tolist())


class Lone(Twice, LateLone):
    pass


class Table(Twice, LateTable):
    pass


class Pooled(Twice, handed.LatePool):
    pass


def job(args: tuple[int, tuple[str, ...], str]) -> list[dict[str, Any]]:
    seed, arms, part = args
    rows = []
    for a in arms:
        way, made = ARMS[a].way, []
        cls = Pooled if isinstance(way, Pool) else Lone if isinstance(way, Told) else Table

        def kind(*given: Any, a: str = a, cls: Any = cls, made: list[Any] = made) -> Any:
            life = cls(*given)
            life.again = []
            pairs, scenes = exp1.stimuli(seed, 4, True)
            life.pairs, life.scenes = pairs, [tuple(s) for s in scenes]
            life.g.slower(ARMS[a].slower)
            made.append(life)
            return life

        row = live(seed, a, PLANS[part], seed, {a: Theirs(way)}, kind)
        rows.append({"doubts": [], "picked": [], "seed": seed, "arm": a, **row,
                     "again": made[0].again})  # fmt: skip
    return rows


def quantities(row: dict[str, Any]) -> dict[str, float]:
    """Those of experiment 2; ``*_full``: the same reading with nothing faded; back_strength:
    how strong the units of the scene that was away still are, stay_strength: of the others."""
    q = exp2.quantities(row)
    tests, again = row["tests"], row["again"]
    n = len(tests[0]["hits"])
    full = {**row, "tests": [{**t, "hits": [again[n * k + s][0] for s in range(n)]}
                             for k, t in enumerate(tests)]}  # fmt: skip
    more = before(full)
    q |= {f"{k}_full": more[k] for k in ("mixed_first", "back_first")}
    away = [x for s in (0, 1) for x in again[n * (1 + s) + s][1] if x]
    stay = [x for k in (0, 1) for s in range(n) if s != k for x in again[n * (1 + k) + s][1] if x]
    q["back_strength"], q["stay_strength"] = (float(np.mean(x or [0.0])) for x in (away, stay))
    return q


if __name__ == "__main__":
    exp1.main(__doc__, ARMS, PLANS, job, quantities, "fades", (8200, 8224))
