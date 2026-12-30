"""Experiment 2: four scenes, and scenes that stay away for twelve minutes. Still no table?

    python research/context-in-field/code/exp2.py --out OUT --seeds 7200 7224
    python research/context-in-field/code/exp2.py --out OUT --check      # recompute from raw

The life, the draws and the readings are those of research/rule-reversal's experiment 5
(``alike``): four scenes, a cue has two rests, any two scenes agree on one of three cues. 240
visits drawn anew every time, then scene 0 stays away for 80 visits, then scene 1.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import exp1
import numpy as np
from doubt import Doubt  # research/rule-reversal/code, as are the next two
from exp3 import Arm as Theirs
from exp3 import live
from exp5 import PLANS as THEIRS
from exp5 import WAY, replace
from exp5 import quantities as before
from ring import Ringing, Shape, Spark, grow


@dataclass(frozen=True)
class Told(Shape):
    told: bool = True  # nothing is heard: the program starts the ring of the scene that is there


class Lone(Ringing):
    """ring.py, asked in the words of rule-reversal's ``live``."""

    def __init__(self, seed: int, way: Shape, total_ms: int, topology: int) -> None:
        super().__init__(seed, way, total_ms, topology)

    @property
    def marks(self) -> dict[int, Spark]:
        return {ring: self.ears[ear] for ring, ear in self.ear_of.items()}

    @property
    def stands(self) -> int:
        going = self.going()
        return going[0] if len(going) == 1 else -3  # none or more than one: no scene

    def change(self, ring: int) -> None:
        """Only for ``Told``: this ring goes, no other can, and no ear is heard any more."""
        was, off = self.going(), 1e9
        for ear in self.ears:
            self.g.retune(ear, off, self.shape.keen, 1.0)
        for r in self.rings:
            self.g.retune(r, self.birth.threshold if r == ring else off, self.shape.fade, 1.0)
        if ring in self.rings and ring not in was:
            one = grow._d([0.0]), grow._i([ring]), grow._d([10.0])
            self.g.lib.sim_inject(self.g.ptr, 1, *one)

    def ask(self, scene: Any, cues: Any, gaps: Any, tries: int, seed: int, taps: int) -> Any:
        assert (tries, taps) == (exp1.TRIES, 3)
        hits, going = exp1.ask(self, exp1.Arm(), scene, cues, gaps, seed)
        at = [[g[0] if len(g) == 1 else -3 for g in per] for per in going]
        return hits / tries, np.array(at)


ARMS = {
    "ring": exp1.Arm(),
    "ring_told": exp1.Arm(Told()),  # the same Sparks, but it never mishears
    "table": exp1.Arm(table=WAY),  # their ``plain``: never doubts what it heard
    "table_told": exp1.Arm(
        table=replace(WAY, told=True)
    ),  # the program says which scene (a ceiling)
}
PLANS = {"alike": replace(THEIRS["alike"], arms=tuple(ARMS))}


def job(args: tuple[int, tuple[str, ...], str]) -> list[dict[str, Any]]:
    seed, arms, part = args
    rows = []
    for a in arms:
        arm = ARMS[a]
        way = arm.table or arm.shape
        kind = Doubt if arm.table else Lone
        rows.append({"doubts": [], "picked": [], "seed": seed, "arm": a,
                     **live(seed, a, PLANS[part], seed, {a: Theirs(way)}, kind)})  # fmt: skip
    return rows


def quantities(row: dict[str, Any]) -> dict[str, float]:
    """Those of rule-reversal's experiment 5. back_right: right scene going (standing) when the
    scene that was away is touched again. alive_240 = units alive when the drawing of all four
    scenes ends (alive: at the end of the life)."""
    q = before(row)
    n = exp1.TRIES
    q["back_right"] = (row["tests"][1]["right"][0] + row["tests"][2]["right"][1]) / 2 / n
    q["alive_240"] = float(row["tests"][0]["alive"])
    q["stood"] = float(np.mean(row["stood"][len(row["stood"]) // 2 :]))
    return q


if __name__ == "__main__":
    exp1.main(__doc__, ARMS, PLANS, job, quantities, "exp2", (7200, 7224))
