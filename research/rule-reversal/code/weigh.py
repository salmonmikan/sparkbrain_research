"""Which scene is it? Every hit and miss since the last scene counts, not two misses in a row.

New next to doubt.py: at every cue each known scene gets +1 if its levels were right about what
came, -1 if they were wrong, 0 if it expects nothing; the scene that was heard gets ``trust`` on
top. The best one stands. What came is written down only when the next touch comes alone, that is
when this visit is over, and all of it into the scene that was best then. So nothing is written
into a scene that is given up again before the visit ends.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from doubt import Doubt, Doubting, Miss
from scene import ALONE


@dataclass(frozen=True)
class Weighing(Doubting):
    trust: float = 0.0  # 0: not this file but doubt.py
    listens: bool = False  # with ``told``: the readings are left to the ear (what is written is
    # always right, but a scene can still be misheard when memory is read)


class Weigh(Doubt):
    way: Weighing

    def __init__(self, seed: int, way: Weighing, total_ms: int, topology: int) -> None:
        super().__init__(seed, way, total_ms, topology)
        self.tally: dict[int, int] = {}  # scene -> hits less misses in this visit
        self.noted: list[Miss] = []  # what came in this visit; not written down yet
        self.latest = -(10**9)  # when the last of it came
        self.began = 0  # when this visit began
        self.ear: int | None = None  # the scene heard last, or the best one of the visit before
        self.best: int | None = None  # the scene that stood after the last cue
        self.clear: int | None = None  # the scene heard in this visit at a touch that came alone

    # -- a visit ---------------------------------------------------------------------------

    def touch(self, places: tuple[int, ...], label: str) -> dict[str, Any]:
        then, _, first = self.last
        if self.way.trust and first and self.g.t - then > ALONE and then > self.latest:
            self.close(then)
        return super().touch(places, label)

    def close(self, now: int) -> None:
        """A touch came alone at ``now``, after cues: the visit is over."""
        if not self.noted:
            return
        for mine in self.noted:
            self.write_into(self.best, mine)
        if self.clear is not None:
            if self.best != self.clear:
                self.row_of[self.clear] = self.row_of.get(self.clear, 0) + 1
            elif self.tally.get(self.clear, 0) > 0:
                self.row_of[self.clear] = 0
        self.noted, self.tally, self.clear, self.began = [], {}, None, now
        if self.heard < now:
            self.ear = self.best
        self.change_to(self.ear)

    def write_into(self, scene: int | None, mine: Miss) -> None:
        if scene == self.stands or scene is None:
            return self.write(mine)
        for spark, right in mine:
            if self.at.get(spark.unit) is spark:
                by = (-1 if right else 1) * self.way.each
                h = self.levels[scene].get(spark.unit, 0.0) + by
                self.levels[scene][spark.unit] = float(np.clip(h, *self.way.ends))

    # -- which scene stands ----------------------------------------------------------------

    def stand(self, scene: int) -> None:
        if not self.way.trust or self.way.told:
            return super().stand(scene)
        if scene not in self.levels:  # a new one: nothing is known about it that could be weighed
            self.close(self.g.t)
            self.ear = self.clear = scene
            return self.change(scene)
        last = self.settled(self.marks[scene].fired)
        if last > self.heard:
            self.heard, self.ear = last, scene
            if self.alone and 0 <= last - self.last[0] <= ALONE and self.latest < self.last[0]:
                self.clear = scene
            self.change_to(self.choose())

    def choose(self) -> int | None:
        if self.ear is None or 0 < self.way.gives_in <= self.row_of.get(self.ear, 0):
            return self.ear
        score = {s: self.tally.get(s, 0) + 0.0 for s in self.marks}
        if self.heard >= self.began:  # else a scene was touched, but which was not heard
            score[self.ear] += self.way.trust
        top = [s for s, x in score.items() if x > max(score.values()) - 1e-9]
        return self.stands if self.stands in top else int(self.lot.choice(top))

    def change_to(self, scene: int | None) -> None:
        """What was born in this visit was born in ``scene``, too, not in the one given up."""
        if scene is None or scene == self.stands:
            return
        for spark in list(self.at.values()):
            if self.noted and spark.t >= self.began and spark.unit not in self.marks:
                self.keep_back(spark, self.way.abroad)
                self.levels[scene].pop(spark.unit, None)
        self.change(scene)

    def judge(self, early: list[int], units: np.ndarray) -> None:
        if not self.way.trust or self.way.told:
            return super().judge(early, units)
        mine = [(s, self.shares(s.target, units)) for s in self.at.values()
                if self.shares(s.source, early)]  # fmt: skip
        for scene in self.marks:
            said = self.expects(scene, mine)
            self.tally[scene] = self.tally.get(scene, 0) + (said is True) - (said is False)
        self.noted.append(mine)
        self.latest = self.g.t
        was, now = self.stands, self.choose()
        if now != was and now is not None:
            self.doubts.append((self.g.t, -1 if was is None else was, now))
        self.change_to(now)
        self.best = self.stands

    # -- reading ---------------------------------------------------------------------------

    def ask(self, *args: Any) -> tuple[np.ndarray, np.ndarray]:
        if not self.way.listens:
            return super().ask(*args)
        was = self.stands
        self.stands = was if self.before is None else self.before
        try:
            return super(Doubt, self).ask(*args)
        finally:
            self.stands = was


__all__ = ["Weigh", "Weighing"]
