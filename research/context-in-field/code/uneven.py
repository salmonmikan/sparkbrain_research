"""Experiment 4: experiment 3 again, but the places of a scene are not touched at the same instant.

Each place of a scene touch comes 0 to ``SPREAD`` ms late, drawn for every place and every touch
(the cues and their rests stay as they were). An ear that wants its places within about 1 ms
(``sharp``) misses such a touch. A ``wide`` ear takes them within about 12 ms, and every other
place holds it back; but the field's own firing can pass for a touch. ``doors``: the same ear
listens to units that fire when their place is touched and never otherwise.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import exp1
import exp2
import numpy as np
from exp2 import Lone, Theirs, Told, live, replace
from ring import Shape, grow

SPREAD = 6  # ms


@contextmanager
def uneven(places: Any, rng: np.random.Generator) -> Iterator[None]:
    """While this holds, touching exactly these places brings each of them a little late."""
    even, these = grow.Growing.inject, set(places)

    def inject(self: Any, schedule: Any) -> None:
        rows = list(schedule)
        if {r[1] for r in rows} == these:
            rows = [(r[0] + float(rng.integers(0, SPREAD + 1)), *r[1:]) for r in rows]
        even(self, rows)

    grow.Growing.inject = inject
    try:
        yield
    finally:
        grow.Growing.inject = even


class Late:
    """Mixed in front of a life: only its scene touches are uneven, in the asking too."""

    def __init__(self, seed: int, *rest: Any) -> None:
        super().__init__(seed, *rest)
        self.late = np.random.default_rng([seed, 41])

    def touch(self, places: tuple[int, ...], label: str) -> Any:
        if not label.startswith("scene"):
            return super().touch(places, label)
        with uneven(places, self.late):
            return super().touch(places, label)

    def ask(self, scene: Any, cues: Any, gaps: Any, tries: int, seed: int, taps: int) -> Any:
        with uneven(scene, np.random.default_rng([seed, 42])):
            return super().ask(scene, cues, gaps, tries, seed, taps)


class LateLone(Late, Lone):
    pass


class LateTable(Late, exp2.Doubt):
    pass


WIDE = {"keen": 12.0, "shun": 0.7, "hear": 2.2}
ARMS = {
    "doors": exp1.Arm(Shape(doors=True, **WIDE)),
    "wide": exp1.Arm(Shape(**WIDE)),  # the same ear, listening to the field itself
    "wide_twice": exp1.Arm(Shape(twice=True, **WIDE)),  # ... and believed at the second hearing
    "ring_told": exp1.Arm(Told()),
    "table": exp2.ARMS["table"],
    "table_told": exp2.ARMS["table_told"],
}
PLANS = {"alike": replace(exp2.PLANS["alike"], arms=tuple(ARMS))}


def heard_by(life: Any, scenes: Any) -> list[int]:
    """For every unit ever born to join a cue to its rest: the scene whose ring it listens to, -1
    if none or more than one."""
    of = [set(life.row[list(s)].tolist()) for s in scenes]
    ring = {r: of.index(set(life.ears[e].source.tolist())) for r, e in life.ear_of.items()}
    mine = [[ring[u] for u in s.source.tolist() if u in ring] for s in life.sparks]
    return [m[0] if len(m) == 1 else -1 for m in mine]


def job(args: tuple[int, tuple[str, ...], str]) -> list[dict[str, Any]]:
    seed, arms, part = args
    rows = []
    for a in arms:
        arm, made = ARMS[a], []
        way = arm.table or arm.shape

        def kind(*given: Any, table: bool = bool(arm.table), made: list[Any] = made) -> Any:
            made.append((LateTable if table else LateLone)(*given))
            return made[-1]

        row = live(seed, a, PLANS[part], seed, {a: Theirs(way)}, kind)
        rows.append({"doubts": [], "picked": [], "seed": seed, "arm": a, **row})
        if not arm.table:
            rows[-1]["heard_by"] = heard_by(made[0], row["scenes"])
    return rows


def quantities(row: dict[str, Any]) -> dict[str, float]:
    """Those of experiment 2, but for the arms with rings sparks_kept counts every scene's own: a
    living unit that joins this cue to this rest and listens to this scene's ring (of 12)."""
    q = exp2.quantities(row)
    if "heard_by" in row:
        pairs = [tuple(r) for _, r in row["pairs"]]
        got = set()
        for (_, label, died, _), scene in zip(row["births"], row["heard_by"], strict=True):
            if died is None and scene >= 0 and label[0] in "XYZW":
                cue = int(label[1])
                if pairs["XYZW".index(label[0]) * 3 + cue] == pairs[scene * 3 + cue]:
                    got.add((scene, cue))
        q["sparks_kept"] = len(got) / len(pairs)
    return q


if __name__ == "__main__":
    exp1.main(__doc__, ARMS, PLANS, job, quantities, "uneven", (7600, 7624))
