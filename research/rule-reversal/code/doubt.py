"""When what a scene expects keeps failing: is the memory wrong, or was the scene misheard?

New next to scene.py: a miss is not written down at once. After ``patience`` misses in a row, a
scene whose levels would have been right about every one of them is taken to be the one that is
really here; it stands from now on, and the misses are written into it and not into the first
one. If no scene would have been right, the rule of this scene has changed: the misses are
written down as before. So they are once a scene, heard at a touch that came alone, has been
doubted ``gives_in`` times without having been right when it was heard. If a miss is followed by
a hit it was an exception, and is written down too.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from scene import ALONE, Placed, Scenes
from turn import Spark


@dataclass(frozen=True)
class Doubting(Placed):
    older: bool = True  # as the plan of experiment 3 has it
    patience: int = 0  # 0: never doubt the scene (scene.py)
    gives_in: int = 0  # doubted this often in a row: it is the rule that changed (0: never)
    guess: bool = False  # doubted for the same reason, but another scene is drawn by lot
    told: bool = False  # nothing is heard: the program says which scene stands (a ceiling)


Miss = list[tuple[Spark, bool]]  # the units of one cue, and which of them were right


class Doubt(Scenes):
    way: Doubting

    def __init__(self, seed: int, way: Doubting, total_ms: int, topology: int) -> None:
        super().__init__(seed, way, total_ms, topology)
        self.heard = float("-inf")  # when a scene was last heard
        self.before: int | None = None  # the scene that stood before this one
        self.open: list[Miss] = []  # misses not written down yet
        self.since = 0  # when the first of them came
        self.alone: list[int] = []  # the last touches that came alone
        self.by_ear = False  # this scene stands since it was heard, not since another was doubted
        self.row_of: dict[int | None, int] = {}  # scene -> doubted this often in a row
        self.doubts: list[tuple[int, int, int]] = []  # when, from which scene, to which
        self.lot = np.random.default_rng([seed, 52])

    def stand(self, scene: int) -> None:
        """Called after every run with the scene heard last, and by ``mark``."""
        if self.way.told:
            return
        if not self.way.patience or scene not in self.levels:
            return self.change(scene)
        last = self.settled(self.marks[scene].fired)
        if last > self.heard:  # heard anew; what was doubted stays doubted until then
            self.heard, self.by_ear = last, True
            self.change(scene)

    def touch(self, places: tuple[int, ...], label: str) -> dict[str, Any]:
        then, _, first = self.last
        if first and self.g.t - then > ALONE:
            self.alone = [*self.alone[-9:], then]
        return super().touch(places, label)

    def change(self, scene: int) -> None:
        if scene != self.stands:
            self.open, self.before = [], self.stands
        super().stand(scene)

    def judge(self, early: list[int], units: np.ndarray) -> None:
        mine = [(s, self.shares(s.target, units)) for s in self.at.values()
                if self.shares(s.source, early)]  # fmt: skip
        right = self.expects(self.stands, mine)
        if not self.way.patience or right is not False:
            if right:
                for miss in self.open:
                    self.write(miss)
                self.open = []
                if self.by_ear:
                    self.row_of[self.stands] = 0
            return self.write(mine)
        if not self.open:
            self.since = self.g.t - 2  # the touch that ended the first miss
        self.open.append(mine)
        if len(self.open) < self.way.patience:
            return
        misses, self.open = self.open, []
        fits = [s for s in self.marks if s != self.stands and self.fits(s, misses)]
        n = self.row_of.get(self.stands, 0)
        if fits and not 0 < self.way.gives_in <= n:
            if self.by_ear and any(0 <= self.heard - t <= ALONE for t in self.alone):
                self.row_of[self.stands] = n + 1
            if self.way.guess:
                fits = [int(self.lot.choice([s for s in self.marks if s != self.stands]))]
            self.move(fits[-1], misses)
        else:
            for miss in misses:
                self.write(miss)

    def move(self, scene: int, misses: list[Miss]) -> None:
        """It is this scene that is here, and what came belongs to it."""
        was = self.stands
        self.doubts.append((self.g.t, -1 if was is None else was, scene))
        for spark in {id(s): s for miss in misses for s, _ in miss}.values():
            if spark.t >= self.since and self.at.get(spark.unit) is spark:  # born here, not there
                self.keep_back(spark, self.way.abroad)
                self.levels[scene].pop(spark.unit, None)
        self.by_ear = False
        self.change(scene)
        for miss in misses:
            self.write(miss)

    def fits(self, scene: int, misses: list[Miss]) -> bool:
        """The scene that stood before this one may also know nothing yet about these cues."""
        said = [self.expects(scene, miss) for miss in misses]
        return all(said) or (scene == self.before and False not in said)

    def expects(self, scene: int | None, mine: Miss) -> bool | None:
        """Is what came what the least held back unit announces? None = this scene holds all of
        them back: it expects nothing."""
        level = self.levels.get(scene, {})
        known = [(level.get(spark.unit, 0.0), not right) for spark, right in mine
                 if self.at.get(spark.unit) is spark]  # fmt: skip
        least, wrong = min(known, default=(1.0, True))
        return None if least >= 0.5 else not wrong

    def write(self, mine: Miss) -> None:
        for spark, right in mine:
            if self.at.get(spark.unit) is spark:
                by = (-1 if right else 1) * self.way.each
                h = float(np.clip(self.held.get(spark.unit, 0.0) + by, *self.way.ends))
                self.keep_back(spark, h)

    def ask(self, *args: Any) -> tuple[np.ndarray, np.ndarray]:
        marks = self.marks
        if self.way.told:
            self.marks = {}  # in the copy, too, nothing is heard
        try:
            return super().ask(*args)
        finally:
            self.marks = marks


__all__ = ["Doubt", "Doubting"]
