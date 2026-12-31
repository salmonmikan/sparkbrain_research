"""A seat can take a changed rule, instead of the changed scene taking another seat.

The field is that of research/context-in-field (experiment 12's ``give``). There a scene is the
three pairs its seat took. When one of them changes, the two others still start its ring, then the
third speaks against it, and a doubt stops the ring; and the three pairs that now come together
fill an open seat, as a new scene would. New (``Bent``):

bend    one unit beside every seat; listens to the memos. It needs three together: two that fit
        the seat, and one that speaks against it and has strained it often enough. Any other that
        speaks against the seat keeps it quiet. When it fires, the seat gives up the pair it had
        for this cue, takes the one that came, and its ring starts.
strain  a pair strains a seat each time it has come against the seat and then the two others that
        fit have come, before anything else did. After ``need`` times its memo has a link to bend.
firm    when the pair the seat had comes again under its ring, all strain on it is gone, and from
        then on it takes twice as many: the old rule still holds, so the other is another scene.
wait    a pair that strains a seat, and against which the seat has never been firm, says nothing
        to the open seats until ``lapse`` has passed since it last did.

late    what the Sparks of this ring say of the pair given up comes 7 ms later from then on, so
        that the new pair is recalled first; their links stay (rule-reversal, experiment 2).

So what decides is whether the old rule still comes.
"""

from __future__ import annotations

import ctypes as ct
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parents[1] / "context-in-field" / "code"))  # last: ours come first

from ring import LOOP, Spark  # noqa: E402
from unsaid import Found, Unsaid  # noqa: E402


@dataclass(frozen=True)
class Bending(Unsaid):
    once: bool = True
    wear: float = 0.05
    need: int = 3  # how often a pair strains a seat before the seat takes it (0: never)
    lapse: float = 180.0  # s
    speak: float = 0.2  # a memo's link to the doubt of a seat it speaks against. With 0.55, as in
    # context-in-field, two such memos made it fire though its ring wasn't going
    each: float = 0.3  # a memo's link to bend, times the threshold: three are enough, two never
    later: float = 7.0  # ms: what a Spark of this ring says of the pair given up comes this much
    # later from then on (rule-reversal, experiment 2), its links left as they are


class Bent(Found):
    shape: Bending

    def __init__(self, seed: int, shape: Bending, total_ms: int, topology: int) -> None:
        self.bends: dict[int, Spark] = {}
        self.strain: dict[tuple[int, int], int] = {}  # witness, ear -> times since the old came
        self.firm: dict[tuple[int, int], int] = {}  # ... -> how often the old came back
        self.held: dict[int, tuple[int, int]] = {}  # witness -> ear it strains, when last
        self.strained: list[tuple[int, int, int]] = []  # when, ear, by which witness
        self.bent: list[tuple[float, int, int, int]] = []  # when, ear, given up, taken instead
        self.came: list[int] = []  # the last three witnesses, the newest last
        super().__init__(seed, shape, total_ms, topology)
        if not shape.need:
            return
        thr, none, long = self.birth.threshold, np.empty(0, int), np.arange(1.0, 45.0, 2.0)
        others = np.repeat([h.unit for h in self.hints.values()], len(long)).tolist()
        for ear in self.hints:
            unit = self.new([], [], [],
                            ([self.nods[ear].unit, *others], [2.0 * thr, *[-3.0] * len(others)],
                             [1.0, *np.tile(long, len(self.hints))]), shape.sums)  # fmt: skip
            self.bends[ear] = Spark(unit, 0, none, none, none, "bend")

    def beside(self) -> dict[int, Spark]:
        return super().beside() | {x.unit: x for x in self.bends.values()}

    def write_says(self, unit: int, ear: int) -> None:
        super().write_says(unit, ear)
        no = self.shape.speak * min(1.0, max(0.0, -self.says[unit][ear] / 0.75))
        self.link(self.memos[unit].unit, self.doubts[ear].unit, no * self.birth.threshold, 1.0)
        if ear in self.bends:
            self.pull(unit, ear)

    def pull(self, unit: int, ear: int) -> None:
        """The link from a memo to the bend of a seat."""
        w, s = self.says[unit][ear], self.shape
        need = s.need * 2 ** self.firm.get((unit, ear), 0)
        ripe = self.strain.get((unit, ear), 0) >= need
        w = s.each if w > 0 or ripe else -1.5 * (w < 0)
        self.link(self.memos[unit].unit, self.bends[ear].unit, w * self.birth.threshold, 1.0)

    def weigh(self, cue: tuple[int, ...], rest: tuple[int, ...], went: list[int]) -> None:
        super().weigh(cue, rest, went)
        if not self.shape.need:
            return
        came = next(u for u, w in self.witness.items() if w[1:] == (cue, rest))
        self.came = [*self.came[-2:], came]
        for ear in {self.ear_of[r] for r in went} - set(self.free):
            if self.says[came][ear] > 0:
                for key in [k for k in self.strain if k[1] == ear and self.rival(k[0], came)]:
                    self.firm[key] = self.firm.get(key, 0) + 1
                    del self.strain[key]
                    self.pull(*key)
                    if self.held.get(key[0], (0, 0))[0] == ear:
                        self.let(key[0])
        first = self.came[0]
        if len({self.witness[u][1] for u in self.came}) < 3:
            return
        for ear in set(self.hints) - set(self.free):
            against, *fit = [self.says[u][ear] for u in self.came]
            if against < 0 < min(fit):
                self.strain[first, ear] = self.strain.get((first, ear), 0) + 1
                self.strained.append((self.g.t, ear, first))
                self.pull(first, ear)
                if not self.firm.get((first, ear)):
                    self.held[first] = ear, self.g.t
                    self.tell_all(first, 0.0)

    def rival(self, a: int, b: int) -> bool:
        return a != b and self.witness[a][1] == self.witness[b][1]

    def tell_all(self, unit: int, w: float) -> None:
        for i, ear in enumerate(self.hints):
            if ear in self.free:
                self.tell_open(unit, ear, w, i)

    def let(self, unit: int) -> None:
        del self.held[unit]
        self.tell_all(unit, self.shape.fresh)

    def run(self, ms: int) -> None:
        super().run(ms)
        for ear, x in self.bends.items():
            if ear not in self.free and x.fired[-1:] > [self.since[ear]]:
                self.give_up(ear, x.fired[-1])
        for unit in [u for u, (_, t) in self.held.items()
                     if self.g.t - t > 1000 * self.shape.lapse]:  # fmt: skip
            self.let(unit)

    def give_up(self, ear: int, t: float) -> None:
        """The seat takes the pair whose memo made its bend fire, for the one it had."""
        self.since[ear] = t
        for new in [u for u, e in self.strain if e == ear]:
            going = any(t - LOOP - 2 <= x <= t for x in self.memos[new].fired[-400:])
            old = [u for u, w in self.says.items() if w[ear] > 0 and self.rival(u, new)]
            if not going or not old:
                continue
            self.bent.append((t, ear, old[0], new))
            for u in self.says:
                if u == new or self.rival(u, new):
                    self.says[u][ear] = self.shape.yes if u == new else self.shape.no
                    self.strain.pop((u, ear), 0)
                    self.firm.pop((u, ear), 0)
                    self.write_says(u, ear)
            if new in self.held:
                self.let(new)
            for u, by in ((old[0], self.shape.later), (new, 0.0)):
                self.put_off(ear, *self.witness[u][1:], by)
        self.wear[ear] = self.shape.worn / 2

    def put_off(self, ear: int, cue: tuple[int, ...], rest: tuple[int, ...], by: float) -> None:
        """What the Sparks that join this cue under this ring to this rest say comes later."""
        ring = next(r for r, e in self.ear_of.items() if e == ear)
        places, units = self.row[list(cue)], self.row[list(rest)]
        for s in self.at.values():
            mine = s.source[~np.isin(s.source, list(self.rings))]
            if ring in s.source and self.shares(mine, places) and self.shares(s.target, units):
                self.g.lib.sim_delay(self.g.ptr, s.unit, ct.c_double(float(s.delay[0]) + by))

    def leave(self, ear: int, i: int, t: float) -> None:
        for d in self.strain, self.firm:
            for key in [k for k in d if k[1] == ear]:
                del d[key]
        super().leave(ear, i, t)
        for unit in [u for u, (e, _) in self.held.items() if e == ear]:
            self.let(unit)
        for unit in self.held:
            self.tell_open(unit, ear, 0.0, i)


__all__ = ["Bending", "Bent"]
