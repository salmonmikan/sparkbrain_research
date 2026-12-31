"""One touch out of rule moves nothing; two cues out of rule do. Used from experiment 4 on.

Where a cue is now and then followed by a rest that is not the rule's, the field of experiment 3
lost its scenes: one such touch was enough for a doubt to stop the ring. New (``Steady``):

two     a doubt needs two cues whose last rest was not this scene's. For every cue and seat there
        is a ``qualm``: a witness of the cue whose pair is against the seat starts it, and it
        keeps itself going like a memo until its cue comes again or a nod, another ring or the
        doubt stops it. The doubt stops its own ring only.
lean    a memo that speaks against a seat holds its hint back only a little: two that fit are
        enough, whatever the third says.
flat    how strongly a memo speaks for or against a seat moves between two values of one size,
        and what its links say is the sign alone, so that a touch out of rule does not wear out
        what a seat stands for.
mild    a pair that came against the seat once, and then the old one came, makes nothing firm;
        only twice or more does (``Bent``).
full    whether three sures go is told by one unit for all open seats, over the whole of a loop,
        and not by each hint from single firings of them, which was a near thing (a little more
        firing elsewhere, and no new scene got a seat). A ring keeps it quiet.
echo    whether a cue has had the same rest twice running was told by a unit in which the memo as
        it was before the cue and the witness add up. How much other firing there was decided it
        as well: about one time in five it missed. Now ``once`` fires at a witness unless the
        memo had been going, and keeps ``again`` from firing.
own     a ring keeps the hint of its own seat quiet for good. Three memos that fit could make it
        fire all the same, and its nod took the sures away.
tally   a seat is let go when it is doubted too often for the touches in which it was right, not
        when too many touches were not its own: here a ring outlasts the first such touch, and
        with some out of rule as well, right seats were let go. Only a doubt that came while its
        ring went counts; the program tells that.
hold    before, a pair that came once with two that fit a seat was kept from the open seats for
        ``lapse``. Now the ring goes on in such a visit, which keeps them quiet: not needed.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

import numpy as np
from ring import LOOP, Spark
from scene import GAP
from shed import Shed, Shedding


@dataclass(frozen=True)
class Steadying(Shedding):
    no: float = -0.6  # flat (-1.5 before)
    two: bool = True
    lean: float = 0.3  # 0: as before
    flat: bool = True
    mild: bool = True
    hold: bool = False
    full: float = 0.38  # what a sure adds up to in ``full``, times the threshold (0: as before)
    echo: float = 14.0  # ms added to GAP: from when on the memo is heard (0: as before)
    own: float = -9.0  # -3: as before
    worn: float = 0.4  # with ``tally`` (0.6 before)
    each_qualm: float = 0.62  # what a qualm adds up to in the doubt
    tally: bool = True  # a seat wears by its doubts, not by every touch that isn't its own


class Steady(Shed):
    shape: Steadying

    def __init__(self, seed: int, shape: Steadying, total_ms: int, topology: int) -> None:
        self.qualms: dict[tuple[tuple[int, ...], int], Spark] = {}  # cue, ear -> its qualm
        self.told = defaultdict[int, float](lambda: -1.0)  # ear -> its last doubt that was counted
        self.ayes: dict[int, Spark] = {}  # witness -> tells ``full`` that its sure goes
        super().__init__(seed, shape, total_ms, topology)
        none, after = np.empty(0, int), np.arange(1.0, LOOP + 1, 2.0)
        k, thr = len(after), self.birth.threshold
        self.even = thr * (1.0 - np.exp(-2.0 / shape.fade))  # every 2 ms: adds up to thr
        if shape.full:
            n = len(self.rings)
            unit = self.new(np.repeat(list(self.rings), k), np.full(n * k, -2.0),
                            np.tile(after, n), ([], [], []), shape.fade)  # fmt: skip
            self.link(unit, unit, -4.0, 1.0)
            self.full = Spark(unit, 0, none, none, none, "full")
            for i, ear in enumerate(self.hints):
                self.link(unit, self.hints[ear].unit, 1.5 * thr, 2.0 + i)
        if not shape.two:
            return
        for ring, ear in self.ear_of.items():
            was = self.doubts[ear].unit
            unit = self.new([], [], [], ([ring] * k, [-2.0] * k, after), shape.fade)
            self.link(ring, was, 0.0, 1.0)
            self.doubts[ear] = Spark(unit, 0, none, none, none, "doubt")
            if ear in self.leaves:
                self.link(was, self.leaves[ear].unit, 0.0, 1.0)
                self.link(unit, self.leaves[ear].unit, 0.5 * thr, 1.0)

    def beside(self) -> dict[int, Spark]:
        more = *self.qualms.values(), *self.ayes.values(), *([self.full] if self.shape.full else [])
        return super().beside() | {x.unit: x for x in more}

    def tell_open(self, unit: int, ear: int, w: float, i: int) -> None:
        if not self.shape.full:
            super().tell_open(unit, ear, w, i)

    def take(self, ear: int, i: int, t: float) -> None:
        super().take(ear, i, t)
        ring = next(r for r, e in self.ear_of.items() if e == ear)
        self.link(ring, self.hints[ear].unit, self.shape.own, 1.0)
        if not self.shape.full:
            return
        self.link(self.full.unit, self.hints[ear].unit, 0.0, 2.0 + i)
        on = [
            u for u, x in self.sures.items() if any(t - LOOP - 2 <= f <= t for f in x.fired[-400:])
        ]
        if (
            len(on) == len({self.witness[u][1] for u in on}) == 3
        ):  # a memo may have missed its start
            self.taken[-1] = t, ear, on
            for u in self.witness:
                self.says[u][ear] = self.shape.yes if u in on else self.shape.no
                self.write_says(u, ear)

    def leave(self, ear: int, i: int, t: float) -> None:
        if self.shape.tally and [t] == self.leaves[ear].fired[-1:] and not self.rang(ear, t):
            self.since[ear] = t
            return
        super().leave(ear, i, t)
        if self.shape.full:
            self.link(self.full.unit, self.hints[ear].unit, 1.5 * self.birth.threshold, 2.0 + i)

    def see(self, cue: tuple[int, ...], rest: tuple[int, ...]) -> None:
        if self.shape.two and not any(c == cue for c, _ in self.qualms):
            s, none, after = self.shape, np.empty(0, int), np.arange(1.0, LOOP + 1, 2.0)
            doors, k, n = list(self.doors), len(after), len(cue)
            nods = [x.unit for x in self.nods.values()]
            for ear in self.hints:
                doubt = self.doubts[ear].unit
                others = [r for r, e in self.ear_of.items() if e != ear]
                stops = [*[doors[p] for p in cue], *nods, doubt, *others]
                w = [*[-1.25 * s.cut / n] * n, *[s.stop] * (len(nods) + 1), *[-3.0] * len(others)]
                out = [doubt] * k, [s.each_qualm * self.even] * k, after
                unit = self.new(np.repeat(stops, k), np.repeat(w, k), np.tile(after, len(stops)),
                                out, s.fade)  # fmt: skip
                self.link(unit, unit, s.loop, float(LOOP))
                self.qualms[cue, ear] = Spark(unit, self.g.t, none, none, none, "qualm")
        super().see(cue, rest)
        s, thr, unit = self.shape, self.birth.threshold, list(self.witness)[-1]
        sure, none, after = self.sures[unit].unit, np.empty(0, int), np.arange(1.0, LOOP, 2.0)
        if s.echo:
            old = next(reversed([a for a, x in self.agains.items() if x.label == "again"]))
            once = self.new([*[self.memos[unit].unit] * len(after), unit],
                            [*[-6.0 * self.even] * len(after), 3.0 * thr],
                            [*(after + GAP - 1.0 + s.echo), 10.0], ([], [], []),
                            s.fade)  # fmt: skip
            new = self.new([once, unit], [-6.0, 3.0 * thr], [1.0, 13.0], ([], [], []), s.fade)
            self.agains[once] = Spark(once, self.g.t, none, none, none, "once")
            self.link(unit, old, 0.0, 10.0)
            self.link(old, sure, 0.0, 3.0)
            self.link(new, sure, s.start, 3.0)
            self.agains[new] = Spark(new, self.g.t, none, none, none, "echo")
        if s.full:
            out = [self.full.unit] * len(after), [s.full * self.even] * len(after), after
            aye = self.new([sure], [2.0], [1.0], out, s.fade)
            self.ayes[unit] = Spark(aye, self.g.t, none, none, none, "aye")

    def write_says(self, unit: int, ear: int) -> None:
        super().write_says(unit, ear)
        s, w, memo = self.shape, self.says[unit][ear], self.memos[unit].unit
        if w and (s.flat or (s.lean and w < 0)):
            by = s.yes if w > 0 else -(s.lean or -s.no)
            self.link(memo, self.hints[ear].unit, by * self.birth.threshold, 1.0)
        if s.two:
            self.link(memo, self.doubts[ear].unit, 0.0, 1.0)
            qualm = self.qualms[self.witness[unit][1], ear].unit
            self.link(unit, qualm, s.start * (w < 0), 3.0)

    def wears(self, ear: int, to: float) -> None:
        s = self.shape
        self.wear[ear] += s.wear * (to - self.wear[ear])
        w = self.wear[ear] / s.worn * self.birth.threshold
        self.link(self.doubts[ear].unit, self.leaves[ear].unit, w, 1.0)

    def run(self, ms: int) -> None:
        super().run(ms)
        if not (self.shape.tally and self.leaves):
            return
        for ear in set(self.hints) - set(self.free):
            if t := next((t for t in self.doubts[ear].fired[-1:] if t > self.told[ear]), 0):
                self.told[ear] = t
                if self.rang(ear, t):
                    self.wears(ear, 1.0)

    def rang(self, ear: int, t: float) -> bool:
        """A doubt can fire while no ring goes, too: then it says nothing about the seat."""
        ring = next(r for r, e in self.ear_of.items() if e == ear)
        return any(t - LOOP - 2 <= x <= t for x in self.rings[ring].fired[-40:])

    def weigh(self, cue: tuple[int, ...], rest: tuple[int, ...], went: list[int]) -> None:
        was = dict(self.wear)
        self.weigh_all(cue, rest, went)
        if self.shape.tally:
            for ear in {self.ear_of[r] for r in went if self.leaves} - set(self.free):
                self.wear[ear] = was[ear]
                came = next(u for u, w in self.witness.items() if w[1:] == (cue, rest))
                if self.says[came][ear] > 0:
                    self.wears(ear, 0.0)
                else:
                    w = self.wear[ear] / self.shape.worn * self.birth.threshold
                    self.link(self.doubts[ear].unit, self.leaves[ear].unit, w, 1.0)

    def weigh_all(self, cue: tuple[int, ...], rest: tuple[int, ...], went: list[int]) -> None:
        if self.shape.mild:
            came = next(u for u, w in self.witness.items() if w[1:] == (cue, rest))
            for ear in {self.ear_of[r] for r in went} - set(self.free):
                if self.says[came][ear] > 0:
                    for key in [k for k, n in self.strain.items()
                                if n == 1 and k[1] == ear and self.rival(k[0], came)]:  # fmt: skip
                        del self.strain[key]
                        self.pull(*key)
        super().weigh(cue, rest, went)
        for u in () if self.shape.hold else list(self.held):
            self.let(u)


__all__ = ["Steady", "Steadying"]
