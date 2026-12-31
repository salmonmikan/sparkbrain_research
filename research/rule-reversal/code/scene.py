"""Two rules that hold in two places: a touch that comes alone tells which one holds now.

New next to turn.py: a touch with no other touch within 42 ms on either side gets a unit of its
own that fires when it comes again. From then until another such unit fires, its *scene* stands.
How far each unit is held back (turn.py's ``hold``) is kept per scene, and is put in place as
soon as the scene stands, before any cue has come. A level wears off only while its scene stands.
"""

from __future__ import annotations

import ctypes as ct
from dataclasses import dataclass
from itertools import combinations
from typing import Any

import numpy as np
from turn import CURRENT, GAP, Life, Pair, Spark, Turning, Way, draw, grow

TAP = 200  # ms between the touches of a scene that is touched more than once
ALONE = 42  # ms on either side: the reach of the rule that joins two touches


@dataclass(frozen=True)
class Placed(Way):
    reach: float = 1.4  # a scene's unit: all links in together, times its threshold
    sure: bool = True  # a scene stands once its unit has fired twice within half a second
    abroad: float = 1.25  # a unit starts held back this far in the other scenes known by then
    older: bool = False  # and in a scene that becomes known later, too
    scenes: bool = False  # held back per scene; False = one level per unit, whatever the scene


class Scenes(Turning):
    def __init__(self, seed: int, way: Placed, total_ms: int, topology: int) -> None:
        super().__init__(seed, way, total_ms, topology)
        self.marks: dict[int, Spark] = {}  # the units that stand for a scene; nothing leaves them
        self.stands: int | None = None  # the one that fired last
        self.levels: dict[int | None, dict[int, float]] = {None: self.held}
        self.last: tuple[int, tuple[int, ...], bool] = (-(10**9), (), False)

    # -- the units of the scenes live beside the others ------------------------------------

    def run(self, ms: int) -> None:
        self.at |= self.marks
        try:
            super().run(ms)
        finally:
            for unit in self.marks:
                del self.at[unit]
        came = [self.settled(s.fired) for s in self.marks.values()]
        if came and max(came) > float("-inf"):
            self.stand(list(self.marks)[int(np.argmax(came))])

    def settled(self, fired: list[float]) -> float:
        """When this unit last said that its scene has come: when it last fired and, with
        ``sure``, had also fired a moment before (100 to 500 ms)."""
        if not self.way.sure:
            return fired[-1] if fired else float("-inf")
        late = [t for t in fired[-40:] if any(100 <= t - s <= 500 for s in fired[-40:])]
        return late[-1] if late else float("-inf")

    def reap(self) -> None:
        for unit in self.marks:
            del self.at[unit]
        super().reap()
        for level in self.levels.values():
            for unit in set(level) - set(self.at):
                del level[unit]
        self.at |= self.marks

    def bear(self, label: str, units: np.ndarray) -> bool:
        born = super().bear(label, units)
        if born and self.stands is not None:
            for scene, level in self.levels.items():
                if scene != self.stands:
                    level[self.sparks[-1].unit] = self.way.abroad
        return born

    # -- which scene it is -----------------------------------------------------------------

    def touch(self, places: tuple[int, ...], label: str) -> dict[str, Any]:
        now, (then, before, first) = self.g.t, self.last
        if self.way.scenes and first and now - then > ALONE:
            self.mark(before)
        self.last = (now, places, now - then > ALONE)
        return super().touch(places, label)

    def mark(self, places: tuple[int, ...]) -> None:
        """This touch came alone: from now on there is a unit that knows it."""
        source, b = self.row[list(places)], self.birth
        if any(set(s.source) == set(source) for s in self.marks.values()):
            return
        n = len(source)
        unit = self.g.birth((source, np.full(n, self.way.reach * b.threshold / n), np.full(n, 3.0)),
                            ([], [], []), threshold=b.threshold, homeo=False, apart=True,
                            fade=b.fade)  # fmt: skip
        if unit < 0:
            raise RuntimeError("no room for a scene")
        none = np.empty(0, int)
        self.marks[unit] = Spark(unit, self.g.t, source, none, none, "scene")
        self.stand(unit)

    def stand(self, scene: int) -> None:
        if scene == self.stands:
            return
        if self.way.older and scene not in self.levels and self.stands is not None:
            self.levels[scene] = {u: self.way.abroad for u in self.at if u not in self.marks}
        was, self.stands = self.held, scene
        self.held = self.levels.setdefault(scene, {})
        for spark in self.at.values():
            old, new = (h.get(spark.unit, 0.0) >= 0.5 for h in (was, self.held))
            if spark.unit not in self.marks and old != new:
                self.hinder(spark, new)

    # -- reading ---------------------------------------------------------------------------

    def ask(self, scene: tuple[int, ...], cues: list[Any], gaps: tuple[int, ...],
            tries: int, seed: int, taps: int) -> tuple[np.ndarray, np.ndarray]:  # fmt: skip
        """On frozen copies: the scene is touched (``taps`` times), and ``gap`` ms after the
        last touch each cue. (gap, cue, place, 0 = by the time the rest is due / 1 = after), and
        which scene stood by then (gap, try): its unit, -1 = none. It stands because its unit
        fired in the copy; nothing else tells the copy where it is."""
        out, stood = np.zeros((len(gaps), len(cues), 16, 2)), np.zeros((len(gaps), tries), int)
        for k in range(tries):
            noise = np.random.SeedSequence([seed, k]).generate_state(1 + len(gaps)).tolist()
            twin, at = self.g.frozen(noise[0], 220 + taps * TAP + max(gaps)), self.stands
            waits = [200, *[TAP] * (taps - 1)]
            fired: dict[int, list[float]] = {unit: [] for unit in self.marks}
            for j, ms in enumerate([*waits, *np.diff([0, *gaps]).tolist()]):
                t, u, _ = twin.run(ms)
                for unit, times in fired.items():
                    times += t[u == unit].tolist()
                came = {unit: self.settled(times) for unit, times in fired.items()}
                if max(came.values(), default=float("-inf")) > float("-inf"):
                    at = max(came, key=lambda unit: came[unit])
                if (j := j - len(waits)) < 0:
                    twin.inject([(0, r, CURRENT) for r in scene])
                    continue
                stood[j, k] = -1 if at is None else at
                self.place(twin, at)
                for i, cue in enumerate(cues):
                    one = twin.frozen(noise[1 + j], 40)
                    one.inject([(0, r, CURRENT) for r in cue])
                    one.run(GAP - 6)
                    for part, ms in enumerate((9, 7)):
                        _, u, _ = one.run(ms)
                        out[j, i, :, part] += [(u == x).sum() for x in one.receptors]
        return out / tries, stood

    def place(self, twin: grow.Growing, scene: int | None) -> None:
        if self.way.hold != "late":
            return
        for unit, spark in self.at.items():
            late = self.levels.get(scene, {}).get(unit, 0.0) >= 0.5
            delay = float(spark.delay[0]) + self.way.later * late
            twin.lib.sim_delay(twin.ptr, unit, ct.c_double(delay))


def stimuli(
    seed: int, scenes: int = 2, alike: bool = False
) -> tuple[list[Pair], list[tuple[int, ...]]]:
    """Three cues with a rest for every scene (row 3s + i: cue i in scene s), and the scenes. Cues
    and scenes come from the same eight places and share one at most. There are six rests: scenes
    0 and 1 have three each of their own; 2 and 3 use those again, each after the next cue, so
    that every rest has one cue at least that it never follows. ``alike`` (four scenes): a cue has
    two rests only, and any two scenes agree on one of the three cues."""
    rng = np.random.default_rng([seed, 31])
    halves = rng.permutation(16).reshape(2, 8)
    first, rests = draw(rng, halves[0], 3 + scenes), draw(rng, halves[1], 6)
    rows = [3 * (s % 2) + (i + s // 2) % 3 for s in range(scenes) for i in range(3)]
    if alike:
        rows = [0, 1, 2, 0, 4, 5, 3, 1, 5, 3, 4, 2]
    return [(first[k % 3], rests[r]) for k, r in enumerate(rows)], first[3:]


def unheard(seed: int, pairs: list[Pair], scenes: list[tuple[int, ...]]) -> list[Pair]:
    """Each of the three cues with a rest that nothing had before: three of all sixteen places,
    none of its cue's, and one at most in common with any other cue, rest, scene or new rest."""
    rng = np.random.default_rng([seed, 35])
    cues = [c for c, _ in pairs[:3]]
    had = [set(x) for x in (*cues, *(r for _, r in pairs), *scenes)]
    while True:  # drawn again from the start if the last cue finds none
        new: list[tuple[int, ...]] = []
        for cue in cues:
            free = [x for x in combinations(sorted(set(range(16)) - set(cue)), 3)
                    if all(len(set(x) & h) < 2 for h in (*had, *map(set, new)))]  # fmt: skip
            if free:
                new.append(free[int(rng.integers(len(free)))])
        if len(new) == 3:
            return list(zip(cues, new, strict=True))


__all__ = ["GAP", "TAP", "Life", "Placed", "Scenes", "stimuli", "unheard"]
