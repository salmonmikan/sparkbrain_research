"""What serves the seats must not weigh on the field. Used from experiment 5 on.

``Steady`` (experiment 4) lost its scene in three visits of ten when one touch in ten was out of
rule. Small tries found several causes one after the other; ``Clear`` mends each.

stay    a memo (the last rest of a cue) goes on until its own cue comes again. Before, every nod
        stopped it, so that after a seat was found the field no longer knew why. What stops it is
        one ``call`` for each cue, a unit that needs two of the three places: before, any place
        did, and cues share places. The same for what stops a qualm.
lull    for this long after a spike of any ring no open seat is told that three sures go.
        (The memos go on now, so the sures do as well.)
slowly  the unit that lets a seat take a changed pair (``Bent``) adds up its three memos over this
        long. The memos started at different times and now keep their own time, so that they
        hardly ever arrive together: with 20 ms it never fired.
after   a pair counts for or against a seat once the next touch of another cue fits the seat as
        well. Without that the step from one scene to another counted, and right seats took
        pairs that no rule had changed to about eight times in a life.
        Nor does it count against a seat where all three pairs are another seat's: that ring went
        in the wrong scene. And what a seat stands for moves by a bend alone: before, every touch
        under its ring moved it a little, and a seat whose scene was away faded into another's.
late    a ring whose beat comes late still goes (``beating``).
alone   only the field's own units weigh in the inhibition that the whole field shares. The units
        that serve the seats fire about 700 times a second, more than the whole field: that
        inhibition drew the thresholds down, and the field then answered any touch with anything.
hush    a Spark that fires holds back the places it does not speak to a little, ``soon`` ms
        before its word arrives. (When a seat takes a changed pair, the words of its Sparks
        are moved in time as in ``Bent``, and this with them.)
"""

from __future__ import annotations

import ctypes as ct
import hashlib
import os
import tempfile
from dataclasses import dataclass
from itertools import permutations
from pathlib import Path
from typing import Any

import bend  # noqa: F401  (finds the folders)
import grow
import numpy as np
from ring import LOOP, Spark
from steady import Steady, Steadying
from unsaid import Found

EDITS = [
    ("    int learn;\n", "    int learn;\n    int alone;\n"),
    ("    if (s->inh > 0 && s->spn) {\n        double c = -s->inh * s->spn / s->n0;",
     "    int weigh = s->spn;\n"
     "    if (s->alone) for (int i = weigh = 0; i < s->spn; i++) weigh += s->sp[i].u < s->n0;\n"
     "    if (s->inh > 0 && weigh) {\n        double c = -s->inh * weigh / s->n0;"),
]  # fmt: skip
MORE = "\n/* Only the field's own units weigh in the inhibition that all share. */\n" + (
    "void sim_alone(Sim *s, int on) { s->alone = on; }\n"
)


def _source() -> Path:
    """rule-reversal's library with EDITS, in the temp folder, named after what it holds. With
    ``alone`` off it does what it did."""
    text = grow.SOURCE.read_text()
    for old, new in EDITS:
        if text.count(old) != 1:
            raise RuntimeError(f"grow.c changed: {old!r} is there {text.count(old)}x")
        text = text.replace(old, new)
    text += MORE
    path = Path(tempfile.gettempdir()) / (
        f"sparkbrain-scene-{hashlib.sha256(text.encode()).hexdigest()[:16]}.c"
    )
    if not path.exists():
        part = path.with_suffix(f".{os.getpid()}")
        part.write_text(text)
        part.replace(path)
    return path


if grow._lib is not None:
    raise RuntimeError("import clear before any field is made")
grow.SOURCE = _source()


@dataclass(frozen=True)
class Clearing(Steadying):
    each: float = 0.255  # what a memo adds in a bend, times the threshold: three fire it, not two
    slowly: float = 60.0  # ms
    call: float = -1.5  # what a call takes from the memos and the qualms of its cue
    each_call: float = 0.7  # what a place adds in a call, times the threshold
    over: float = 5.0  # ms more than a loop for which a call stops them
    lull: float = 70.0  # ms
    alone: bool = True
    hush: float = 0.5  # times the threshold (0: not)
    soon: float = 4.0  # ms
    after: int = 1  # how many other cues must fit the seat after a pair for or against it
    pace: float = 0.0  # what a seat stands for moves by a bend alone (0.1 before: by every touch)
    known: bool = True  # a pair does not count against a seat where all three are another seat's
    # What an ear that fires does to the other ears, times the threshold. None: what ``hush`` above
    # says, as it was run in experiments 5 to 10. That was a mistake: context-in-field's seats call
    # this ``hush`` too (-6), so the ears urged each other on. See notes/ears_20270102.md.
    among: float | None = None


def beating(life: Steady) -> list[int]:
    """The rings that go, also where the last beat is late. A round takes 20 ms, now and then 25
    to 40, and a ring not heard for 22 was taken for silent: once in 14 touches."""
    last = {r: x.fired[-1] for r, x in life.rings.items() if x.fired}
    return [r for r, t in last.items() if t > life.g.t - 2 * LOOP - 2 and t == max(last.values())]


class Clear(Steady):
    shape: Clearing

    def __init__(self, seed: int, shape: Clearing, total_ms: int, topology: int) -> None:
        self.calls: dict[tuple[int, ...], Spark] = {}  # cue -> what stops its memos
        self.lulls: list[Spark] = []
        self.open: dict[tuple[int, int], set[tuple[int, ...]]] = {}  # ... -> cues that fitted since
        self.cue: tuple[int, ...] = ()  # while the units of a new pair are being made
        super().__init__(seed, shape, total_ms, topology)
        self.g.lib.sim_alone(self.g.ptr, int(shape.alone))
        if shape.among is not None:
            for a, b in permutations(self.ears, 2):
                self.link(a, b, shape.among * self.birth.threshold, 0.5)
        rings, after = list(self.rings), np.arange(1.0, shape.lull, 2.0)
        w, k = 3.0 * self.birth.threshold, len(after)
        out = [self.full.unit] * k, [-2.0] * k, after
        unit = self.new(rings, [w] * len(rings), [1.0] * len(rings), out, 1.0)
        self.lulls.append(self.spark(unit, "lull"))

    def spark(self, unit: int, label: str) -> Spark:
        none = np.empty(0, int)
        return Spark(unit, 0, none, none, none, label)

    def going(self) -> list[int]:
        return super().going() or beating(self)

    def beside(self) -> dict[int, Spark]:
        return super().beside() | {x.unit: x for x in (*self.calls.values(), *self.lulls)}

    def new(self, source: Any, w: Any, delay: Any, out: tuple[Any, Any, Any], fade: float) -> int:
        """Three kinds of units that ``see`` and ``Bent`` make are made otherwise."""
        s = self.shape
        if not len(source) and len(out[0]) == 1 + 22 * len(self.hints):  # a bend
            fade = s.slowly
        elif self.cue and len(source):
            came = next(reversed(self.witness), None)
            places = {list(self.doors)[p] for p in self.cue}
            if came not in self.memos and source[-1] == came:  # the memo of this pair
                kept = [len(source) - 1]
            elif len(out[0]) and out[0][0] in {x.unit for x in self.doubts.values()}:  # a qualm
                kept = [i for i, u in enumerate(source) if u not in places]
            else:
                return super().new(source, w, delay, out, fade)
            after = np.arange(1.0, LOOP + s.over, 2.0).tolist()
            stop = [self.calls[self.cue].unit] * len(after), [s.call] * len(after), after
            source, w, delay = (
                [*a, *(list(b)[i] for i in kept)]
                for a, b in zip(stop, (source, w, delay), strict=True)
            )
        return super().new(source, w, delay, out, fade)

    def see(self, cue: tuple[int, ...], rest: tuple[int, ...]) -> None:
        if cue not in self.calls:
            doors, n, s = list(self.doors), len(cue), self.shape
            unit = self.new([doors[p] for p in cue], [s.each_call * self.birth.threshold] * n,
                            [1.0] * n, ([], [], []), 4.0)  # fmt: skip
            self.calls[cue] = self.spark(unit, "call")
        self.cue = cue
        super().see(cue, rest)
        self.cue = ()

    def weigh_all(self, cue: tuple[int, ...], rest: tuple[int, ...], went: list[int]) -> None:
        """A pair counts for or against a seat if the last rests of the two other cues fit it and
        the next touch of another cue does, too: where one scene ends and another begins the old
        scene's ring and memos still go."""
        Found.weigh(self, cue, rest, went)
        came = next(u for u, w in self.witness.items() if w[1:] == (cue, rest))
        rung = {self.ear_of[r] for r in went}
        for ear in set(self.hints) - set(self.free):
            right = self.says[came][ear] > 0
            fit = {self.witness[u][1] for u, x in self.memos.items()
                   if self.witness[u][1] != cue and self.says[u][ear] > 0
                   and x.fired[-1:] > [self.g.t - LOOP - 4]}  # fmt: skip
            for key in [k for k in self.open if k[1] == ear]:
                if right and self.witness[key[0]][1] != cue:
                    self.open[key].add(cue)
                    if len(self.open[key]) < self.shape.after:
                        continue
                    self.count(*key, came)
                del self.open[key]
            if len(fit) == 2 and (right or ear in rung) or right and ear in rung:
                if self.shape.after:
                    self.open[came, ear] = set()
                else:
                    self.count(came, ear, came)

    def count(self, unit: int, ear: int, now: int) -> None:
        """The pair came where the seat's scene was: for the seat, or against it."""
        if self.says[unit][ear] > 0:
            for key in [k for k in self.strain if k[1] == ear and self.rival(k[0], unit)]:
                del self.strain[key]
                self.pull(*key)
            return
        cues = {self.witness[u][1] for u in (unit, now)}
        three = {unit, now} | {u for u, x in self.memos.items() if self.witness[u][1] not in cues
                               and x.fired[-1:] > [self.g.t - LOOP - 4]}  # fmt: skip
        if self.shape.known and any(all(self.says[u][e] > 0 for u in three)
                                    for e in set(self.hints) - set(self.free) - {ear}):  # fmt: skip
            return
        self.strain[unit, ear] = self.strain.get((unit, ear), 0) + 1
        self.strained.append((self.g.t, ear, unit))
        self.pull(unit, ear)

    def leave(self, ear: int, i: int, t: float) -> None:
        super().leave(ear, i, t)
        self.open = {k: x for k, x in self.open.items() if k[1] != ear}

    def bear(self, label: str, units: np.ndarray) -> bool:
        n, s = len(self.sparks), self.shape
        born = super().bear(label, units)
        for x in self.sparks[n:] if s.hush else ():
            much = ct.c_double(s.hush * self.birth.threshold)
            delay = ct.c_double(max(1.0, float(x.delay[0]) - s.soon))
            for u in self.row[~np.isin(self.row, x.target)].tolist():
                if self.g.lib.sim_hush(self.g.ptr, x.unit, u, much, delay) < 0:
                    raise RuntimeError("no room for links")
        return born


__all__ = ["Clear", "Clearing", "beating"]
