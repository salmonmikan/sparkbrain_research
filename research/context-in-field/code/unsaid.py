"""Experiment 10: no scene is ever announced. Do scenes come to be in the field all the same?

    python research/context-in-field/code/unsaid.py --out OUT --seeds 8800 8824
    python research/context-in-field/code/unsaid.py --out OUT --check      # recompute from raw

The field of experiment 9 (witnesses, memos, hints), but no touch ever says which scene it is, so
no ear learns anything, and a hint stands for no scene until it has taken one. New (``Found``):

sure   one for every witness; starts when the witness fires while its memo has been going since
       the time before, that is, when the same cue has had the same rest twice running (a unit of
       its own, ``again``, tells this). It keeps itself going and is stopped like a memo;
open   a hint that has taken nothing listens to every sure a little: three together are enough.
       The hints differ only in how late they hear, and the first to fire silences the rest.
       When it fires it takes what the memos say: up for those going, down for the others. A
       ring that is going keeps every open hint quiet;
doubt  one beside every ring; fires when its ring and a memo that speaks against that scene go
       together, and stops every ring. Then the field stands in no scene.

And two cares about what the other Sparks learn, without which the scene is found but the wrong
rests are remembered in it:

meek   a Spark born while no ring goes is silenced by every ring;
shy    nothing is born under a ring whose scene knows another rest for this very cue.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import exp1
import numpy as np
from clue import Clued, Clues, now
from exp1 import TRIES
from exp2 import Told
from exp5 import reading  # research/rule-reversal/code
from ring import LOOP, Spark
from run import seconds
from scene import GAP, TAP, stimuli
from seats import NEAR
from uneven import LateLone


@dataclass(frozen=True)
class Unsaid(Clues):
    open: float = 0.73
    cut: float = 1.0  # so that a cue that shares a place with another doesn't stop its memos
    fresh: float = 0.3  # a sure's link to an open hint, times the threshold
    again: bool = True  # an open hint listens to sures (or, False: to memos)
    meek: bool = True  # a Spark born in no scene is silent while a ring goes
    shy: bool = True  # nothing is born in a scene that knows another rest for this cue
    against: float = 0.55  # a ring's link to its doubt, and that of a memo against it
    calm: bool = False  # doubts listen to sures: once against the scene is not enough
    runs: int = 2  # how often running a cue has to have the same rest to be sure
    once: bool = False  # a sure that is going isn't started again (or it would count twice)
    wear: float = 0.0  # step of the link from a doubt to its ``leave`` (0: a seat is for ever)
    worn: float = 0.6  # at this strength one doubt makes ``leave`` fire, and the seat is open again


class Found(Clued):
    shape: Unsaid

    def __init__(self, seed: int, shape: Unsaid, total_ms: int, topology: int) -> None:
        self.sures: dict[int, Spark] = {}
        self.agains: dict[int, Spark] = {}
        self.doubts: dict[int, Spark] = {}
        self.taken: list[tuple[float, int, list[int]]] = []  # when, ear, the witnesses it took
        self.leaves: dict[int, Spark] = {}
        self.gone: list[tuple[float, int]] = []  # when, ear
        super().__init__(seed, shape, total_ms, topology)
        thr, none, after = self.birth.threshold, np.empty(0, int), np.arange(1.0, LOOP, 2.0)
        ring_of = {e: r for r, e in self.ear_of.items()}
        rings = list(self.rings)
        halt = (np.repeat(rings, len(after)).astype(int), np.full(len(after) * len(rings), -2.0),
                np.tile(after, len(rings)))  # fmt: skip
        for ear, hint in self.hints.items():
            unit = self.new([ring_of[ear]], [shape.against * thr], [1.0], halt, shape.sums)
            self.doubts[ear] = Spark(unit, 0, none, none, none, "doubt")
            for r in rings:
                self.link(r, hint.unit, -3.0, 1.0)
            for h in self.hints.values():
                if h.unit != hint.unit:
                    self.link(hint.unit, h.unit, -3.0, 0.5)
        self.since = dict.fromkeys(self.hints, -1.0)  # open since
        self.wear = dict.fromkeys(self.hints, shape.worn / 2)
        for ear, doubt in self.doubts.items() if shape.wear else ():
            unit = self.new([doubt.unit], [0.5 * thr], [1.0], ([], [], []), 1.0)
            self.leaves[ear] = Spark(unit, 0, none, none, none, "leave")
        self.free = list(self.hints)
        self.odd = False

    def beside(self) -> dict[int, Spark]:
        more = (*self.agains.values(), *self.doubts.values(), *self.leaves.values())
        return super().beside() | {x.unit: x for x in more}

    def see(self, cue: tuple[int, ...], rest: tuple[int, ...]) -> None:
        super().see(cue, rest)
        unit = list(self.witness)[-1]
        s, thr, none = self.shape, self.birth.threshold, np.empty(0, int)
        doors, after = list(self.doors), np.arange(1.0, LOOP, 2.0)
        k, nods, n = len(after), [x.unit for x in self.nods.values()], len(cue)
        echo = np.arange(GAP + 10.0, GAP + 10.0 + LOOP, 2.0)  # the memo as it was before its cue
        each = 0.95 * thr * (1.0 - np.exp(-2.0 / s.fade))
        sure = self.memos[unit].unit
        for _ in range(s.runs - 1):  # each tells whether the one before was going already
            again = self.new([*[sure] * len(echo), unit],
                             [*[each] * len(echo), 1.15 * thr], [*echo, 10.0], ([], [], []),
                             s.fade)  # fmt: skip
            self.agains[again] = Spark(again, self.g.t, none, none, none, "again")
            sure = self.new([*np.repeat([doors[p] for p in cue], k).tolist(),
                             *np.repeat(nods, k).tolist(), again],
                            [*[-s.cut / n] * (n * k), *[s.stop] * (len(nods) * k), s.start],
                            [*np.tile(after, n + len(nods)).tolist(), 3.0],
                            ([again] * k, [-3.0] * k, after) if s.once else ([], [], []),
                            s.fade)  # fmt: skip
            self.link(sure, sure, s.loop, float(LOOP))
            self.agains[sure] = Spark(sure, self.g.t, none, none, none, "sure")
        self.sures[unit] = self.agains[sure]
        for i, ear in enumerate(self.hints):
            if ear in self.free:
                self.tell_open(unit, ear, s.fresh, i)
            elif any(w[ear] > 0 for u, w in self.says.items() if self.witness[u][1] == cue):
                self.says[unit][ear] = s.no  # here this cue has had another rest
                self.write_says(unit, ear)

    def touch(self, places: tuple[int, ...], label: str) -> dict[str, Any]:
        now, went = self.g.t, self.going()
        cue = tuple(p for p, d in enumerate(self.doors.values())
                    if any(now - 42 <= x <= now - 10 for x in d.fired[-3:]))  # fmt: skip
        ears = [self.ear_of[r] for r in went]
        self.odd = self.shape.shy and any(
            c == cue and r != tuple(places) and any(self.says[u][e] > 0 for e in ears)
            for u, (_, c, r) in self.witness.items()
        )
        return super().touch(places, label)

    def bear(self, label: str, units: np.ndarray) -> bool:
        if self.odd:
            return False
        if self.going() or not self.shape.meek:
            return super().bear(label, units)
        birth, after = self.g.birth, np.arange(1.0, LOOP, 2.0)
        rings = np.repeat(list(self.rings), len(after))

        def meek(inp: Any, out: Any, **how: Any) -> int:
            more = rings, np.full(len(rings), -1.0), np.tile(after, len(self.rings))
            return birth(tuple(np.concatenate(x) for x in zip(inp, more, strict=True)), out, **how)

        self.g.birth = meek
        try:
            return super().bear(label, units)
        finally:
            del self.g.birth

    def tell_open(self, unit: int, ear: int, w: float, i: int) -> None:
        source = (self.sures if self.shape.again else self.memos)[unit].unit
        self.link(source, self.hints[ear].unit, w * self.birth.threshold, 2.0 + i)

    def write_says(self, unit: int, ear: int) -> None:
        w, thr, memo = self.says[unit][ear], self.birth.threshold, self.memos[unit].unit
        self.link(memo, self.hints[ear].unit, w * thr, 1.0)
        no = self.shape.against * min(1.0, max(0.0, -w / 0.75))
        source = self.sures[unit].unit if self.shape.calm else memo
        self.link(source, self.doubts[ear].unit, no * thr, 1.0)

    def weigh(self, cue: tuple[int, ...], rest: tuple[int, ...], went: list[int]) -> None:
        s = self.shape
        for ear in {self.ear_of[r] for r in went if s.wear} - set(self.free):
            said = next(self.says[u][ear] for u, w in self.witness.items() if w[1:] == (cue, rest))
            self.wear[ear] += s.wear * ((said <= 0) - self.wear[ear])
            w = self.wear[ear] / s.worn * self.birth.threshold
            self.link(self.doubts[ear].unit, self.leaves[ear].unit, w, 1.0)
        super().weigh(cue, rest, went)
        if len(went) == 1:
            for unit, (_, c, _) in self.witness.items():
                if c == cue:
                    self.write_says(unit, self.ear_of[went[0]])

    def run(self, ms: int) -> None:
        super().run(ms)
        for i, ear in enumerate(self.hints):
            if ear in getattr(self, "free", []):
                if t := next((t for t in self.hints[ear].fired if t > self.since[ear]), 0):
                    self.take(ear, i, t)
            elif ear in self.leaves and self.leaves[ear].fired[-1:] > [self.since[ear]]:
                self.leave(ear, i, self.leaves[ear].fired[-1])

    def leave(self, ear: int, i: int, t: float) -> None:
        """The seat is open again: its links are as they were before it was taken."""
        self.gone.append((t, ear))
        self.since[ear], self.wear[ear] = self.g.t, self.shape.worn / 2
        self.free.append(ear)
        for r in self.rings:
            self.link(r, self.hints[ear].unit, -3.0, 1.0)
        for u in self.witness:
            self.says[u][ear] = 0.0
            self.write_says(u, ear)
            self.tell_open(u, ear, self.shape.fresh, i)

    def take(self, ear: int, i: int, t: float) -> None:
        source = self.sures if self.shape.calm else self.memos
        on = [u for u, m in source.items() if any(t - LOOP - 2 <= x <= t for x in m.fired[-400:])]
        self.free.remove(ear)
        self.taken.append((t, ear, on))
        self.since[ear] = t
        for r, e in self.ear_of.items():
            if e != ear:
                self.link(r, self.hints[ear].unit, 0.0, 1.0)
        cues = {self.witness[u][1] for u in on}
        for u in self.witness:
            self.tell_open(u, ear, 0.0, i)
            if self.witness[u][1] in cues:
                self.says[u][ear] = self.shape.yes if u in on else self.shape.no
            self.write_says(u, ear)


ARMS = {
    "found": exp1.Arm(Unsaid()),
    "hasty": exp1.Arm(Unsaid(again=False)),  # an open hint listens to memos: once is enough
    "blind": exp1.Arm(Clues(clue=False)),  # nothing can ever start a ring
    "loud": exp1.Arm(Unsaid(meek=False, shy=False)),  # the scene is found, no care is taken
    "told": exp1.Arm(Told()),  # upper mark: scenes are touched, and the program sets the ring
}


@dataclass(frozen=True)
class Plan:
    visits: int
    read: int  # the last ones, in which cues are tried on frozen copies
    arms: tuple[str, ...]


PLANS = {"unsaid": Plan(320, 80, tuple(ARMS))}


def live(seed: int, name: str, plan: Plan, arm: Any = None, slip: float = 0.0) -> dict[str, Any]:
    """slip: how often a cue is followed by its other rest, the one it has in other scenes."""
    shape, (pairs, scenes) = (arm or ARMS[name]).shape, stimuli(seed, 4, True)
    odd = np.random.default_rng([seed, 112]).random((plan.visits, 6)) < slip
    rng = np.random.default_rng([seed, 102])
    n = plan.visits
    where = rng.integers(0, 4, n).tolist()
    order = [[rng.permutation(3).tolist() for _ in range(2)] for _ in where]
    wait = rng.integers(900, 1500, (n, 7))
    total = 3000 + int(wait.sum()) + n * (3 * TAP + 6 * (NEAR + GAP + 2))
    told = name == "told"
    kind = Found if isinstance(shape, Unsaid) else LateLone if told else Clued
    life: Any = kind(seed, shape, total, seed)
    cues = [p[0] for p in pairs[:3]]
    stood: list[list[int]] = []
    reads: list[dict[str, Any]] = []

    def ring_of(scene: int) -> int:
        source = set(life.row[list(scenes[scene])].tolist())
        return next((r for r, x in life.marks.items() if set(x.source.tolist()) == source), -2)

    def standing() -> int:
        """Which ring goes: its scene if the program set it, else the number of its ear."""
        if told:
            return next((c for c in range(4) if life.stands == ring_of(c)), -1)
        return list(life.ears).index(life.ear_of[r]) if (r := life.stands) in life.ear_of else -1

    life.run(3000)
    for v, s in enumerate(where):
        for tap in range(3):
            life.run((TAP - 2) * (tap > 0))
            if told:
                life.touch(scenes[s], f"scene{s}")
            else:
                life.run(2)
        if told and ring_of(s) in life.marks:
            life.change(ring_of(s))
        life.run(int(wait[v, 0]))
        stood.append([])
        for k, i in enumerate(i for cycle in order[v] for i in cycle):
            stood[-1].append(standing())
            if k in (0, 3, 5) and v >= n - plan.read:
                reads.append({"v": v, "k": k, "hits": now(life, cues, seed + 10**6)})
            cue, rest = pairs[i + 3 * s]
            if odd[v, k]:
                rest = next(r for c, r in pairs if c == cue and r != rest)
            life.touch(cue, f"{'XYZW'[s]}{i}:cue")
            life.run(GAP - 2)
            life.touch(rest, f"{'XYZW'[s]}{i}{'?' * int(odd[v, k])}")
            life.run(int(wait[v, k + 1]))
    row = {
        "pairs": pairs,
        "where": where,
        "order": order,
        "read_part": n - plan.read,
        "stood": stood,
        "reads": reads,
        "alive": len(life.at),
        "births": [[s.t, s.label, s.died, len(s.fired)] for s in life.sparks],
        "hz": seconds(life.rate),
    }
    if slip:
        row["odd"] = odd.astype(int).tolist()
    if isinstance(life, Found):
        row["taken"] = [[round(t), list(life.ears).index(e), [life.witness[u][1:] for u in on]]
                        for t, e, on in life.taken]  # fmt: skip
        row["gone"] = [[round(t), list(life.ears).index(e)] for t, e in life.gone]
        row["doubted"] = [[list(life.ears).index(e), round(t)] for e, d in life.doubts.items()
                          for t in d.fired]  # fmt: skip
    return row


def job(args: tuple[int, tuple[str, ...], str]) -> list[dict[str, Any]]:
    seed, arms, part = args
    return [{"seed": seed, "arm": a, **live(seed, a, PLANS[part])} for a in arms]


def quantities(row: dict[str, Any]) -> dict[str, float]:
    """An ear's scene is the one it stood in most often at the last cue of a visit, in the 80
    visits BEFORE the read part; everything else is counted in the read part. turn_k: at cue k of
    a visit to another scene than the one before, does a ring go whose ear has this scene?
    stay_k: the same in a visit to the same scene. *_first_k: how often the right rest comes
    first then. scenes: how many of the four have an ear."""
    pairs = [(tuple(c), tuple(r)) for c, r in row["pairs"]]
    where, stood, start = row["where"], np.array(row["stood"]), row["read_part"]
    before = [(stood[v, 5], where[v]) for v in range(max(0, start - 80), start) if stood[v, 5] >= 0]
    of = {}
    for ear in {e for e, _ in before}:
        n = np.bincount([s for e, s in before if e == ear], minlength=4)
        of[int(ear)] = int(n.argmax())
    q: dict[str, float] = {"scenes": float(len(set(of.values()))),
                           "all_four": float(len(set(of.values())) == 4),
                           "alive": float(row["alive"]), "ears": float(len(of)),
                           "max_hz": max(row["hz"])}  # fmt: skip
    kind = {v: "turn" if where[v] != where[v - 1] else "stay" for v in range(start, len(where))}
    if "taken" in row:  # seats; without all three pairs of a scene; with pairs of no one scene
        real = [{(tuple(c), tuple(r)) for c, r in row["pairs"][3 * s : 3 * s + 3]}
                for s in range(4)]  # fmt: skip
        got = [{(tuple(c), tuple(r)) for c, r in on} for _, _, on in row["taken"]]
        q |= {"seats": float(len(got)), "short": float(sum(g not in real for g in got)),
              "mixed": float(sum(not any(g <= r for r in real) for g in got))}  # fmt: skip
        q["doubts"] = float(len(row["doubted"]))
    for name in ("turn", "stay"):
        at = [v for v, x in kind.items() if x == name]
        for k in range(6):
            q[f"{name}_{k}"] = float(np.mean([of.get(int(stood[v, k]), -1) == where[v]
                                              for v in at]))  # fmt: skip
        for k in (0, 3, 5):
            got = [reading(np.array(r["hits"], float) / TRIES, pairs, where[r["v"]])[0]
                   for r in row["reads"] if r["k"] == k and kind[r["v"]] == name]  # fmt: skip
            q[f"{name}_first_{k}"] = float(np.mean(got))
    return q


if __name__ == "__main__":
    exp1.main(__doc__, ARMS, PLANS, job, quantities, "unsaid", (8800, 8824))
