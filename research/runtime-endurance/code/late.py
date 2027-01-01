"""The runtime's life with one rule more: a Spark that was wrong speaks later, or more softly.

A Spark is judged when its own cue came (the runtime knows a cue by the places touched 8 to 40
ms before) and then a touch that could be the rest. It was right if more than half of its target
is in that touch, else wrong. Wrong adds ``each`` to how far it is held back (0 to 1),
right takes it off. From 0.5 on it is held back: what it says arrives ``later`` ms later. Its
links are left as they are.
"""

from __future__ import annotations

import ctypes as ct
from dataclasses import dataclass

import numpy as np
from life import ARMS, Arm, Life, Spark, _d, _i


@dataclass(frozen=True)
class Late(Arm):
    later: float = 0.0  # ms
    each: float = 0.3
    ease_s: float = float("inf")  # held back wears off with time, to 1/e
    judge: str = "own"  # spoke: also at cues that are not its own, if it fired and was due now;
    # near: at every cue that shares more than half of its own
    ear: bool = False  # a cue is its own if more than half of it is what the Spark listens to
    often: float = 0.4
    rival: str = ""  # wrong only if a right one listens to more than half the same (most), to
    # exactly the same (same), or the same as the one that foretold best (best)
    lot: bool = False  # another living Spark is held back in its place, drawn by lot
    weaken: float = 0.0  # instead: a wrong one loses this share of its links ...
    floor: float = 0.3  # ... but not below this share of full strength


def _late(base: str, **more: float | bool) -> Late:
    b = ARMS[base]
    return Late(b.flags, b.rule, b.birth, **more)  # type: ignore[arg-type]


FORMS = {
    "full": _late("full"),
    "full-late": _late("full", later=7.0, ease_s=300.0),
    "full-stay": _late("full", later=7.0),
    "full-spoke": _late("full", later=7.0, judge="spoke"),
    "full-lot": _late("full", later=7.0, lot=True),
    "full-weak": _late("full", weaken=0.3),
    "refill": _late("refill"),
    "refill-stay": _late("refill", later=7.0),
    "refill-near": _late("refill", later=7.0, judge="near"),
    "refill-ear": _late("refill", ear=True),
    "refill-ear-stay": _late("refill", later=7.0, judge="ear", ear=True),
    "refill-ear-rival": _late("refill", later=7.0, judge="ear", ear=True, rival="most"),
    "refill-ear-same": _late("refill", later=7.0, judge="ear", ear=True, rival="same"),
    "refill-ear-best": _late("refill", later=7.0, judge="ear", ear=True, rival="best"),
}


def shares(its: list[int], units: list[int]) -> bool:
    return 2 * len(set(its) & set(units)) > len(its)


class LateLife(Life):
    arm: Late

    def __init__(self, arm: Late, noise_seed: int, topology_seed: int = 41) -> None:
        super().__init__(arm, noise_seed, topology_seed)
        self.held: dict[int, float] = {}  # number of the Spark -> 0..1
        self.lot = np.random.default_rng([noise_seed, 7])
        self.judged = [0, 0]  # right, wrong
        self.heard: dict[int, list[set[int]]] = {}  # number -> what came first, last 50 times

    def copy(self, noise_seed: int, *, learns: bool) -> LateLife:
        twin = super().copy(noise_seed, learns=learns)
        assert isinstance(twin, LateLife)
        twin.held, twin.judged = dict(self.held), list(self.judged)
        twin.heard = {k: list(v) for k, v in self.heard.items()}
        twin.lot = np.random.default_rng([noise_seed, 7])
        return twin

    def _meet(self, places: tuple[int, ...], label: str) -> None:
        now, units = self.t, [self.receptors[p] for p in places]
        early = [u for at, u in self.felt if now - 40 <= at <= now - 8]
        before = sorted({u for t, u in self.touched if 8 <= now - t <= 40})
        at_cue = {"own": lambda s: s.cue.before == before, "spoke": lambda s: self._spoke(s, now),
                  "near": lambda s: shares(s.cue.before, before),
                  "ear": lambda s: shares(before, s.source)}[self.arm.judge]  # fmt: skip
        there = [s for s in self.sparks if at_cue(s)]
        super()._meet(places, label)
        if len(early) < 2 or not (self.arm.later or self.arm.weaken):
            return
        fits = {s.number: len(set(s.target) & set(units)) for s in there
                if s in self.sparks and shares(s.target, units)}  # fmt: skip
        if self.arm.rival == "best":
            fits = {k: n for k, n in fits.items() if n == max(fits.values())}
        ears = [set(s.source) for s in there if s.number in fits]
        for s in there:
            if s not in self.sparks:
                continue
            right = shares(s.target, units)
            if self.arm.rival == "best" and right and s.number not in fits:
                continue  # another one foretold it better: neither right nor wrong
            if self.arm.rival and not right and not any(self._alike(s, x) for x in ears):
                continue
            self.judged[not right] += 1
            if self.arm.weaken:
                if not right:
                    args = (ct.c_double(self.arm.weaken), ct.c_double(self.arm.floor))
                    self.lib.sim_weaken(self.ptr, s.unit, *args)
                continue
            who = self.sparks[int(self.lot.integers(len(self.sparks)))] if self.arm.lot else s
            by = -self.arm.each if right else self.arm.each
            h = self.held.get(who.number, 0.0) + by
            self._hold(who, min(max(h, 0.0), 1.0))

    def _whose(self, before: list[int], now: list[int]) -> Spark | None:
        if not self.arm.ear:
            return super()._whose(before, now)
        those = [s for s in self.sparks if s.cue.now == now and shares(before, s.source)]
        return max(those, key=lambda s: len(set(before) & set(s.source)), default=None)

    def _learn_cue(self, s: Spark, now: int, early: dict[int, float]) -> None:
        """Its links are wired anew here, with the delay of ``lag``: hold it back again."""
        super()._learn_cue(s, now, early)
        if self.arm.ear:
            self._listen(s, now, early)
        if s.number in self.held:
            self._hold(s, self.held[s.number])

    def _listen(self, s: Spark, now: int, early: dict[int, float]) -> None:
        """It listens only to what fired in ``often`` of the comings, and as many of those must
        come as came in all but the share ``poor`` (the runtime counts any place)."""
        r, comings = self.birth, sum(s.cue.sizes)
        least = min(self.arm.often * comings, max(n for _, n, _ in s.cue.count))
        s.source = [int(u) for u, n, _ in s.cue.count if n >= least]
        its = self.heard[s.number] = [*self.heard.get(s.number, [])[-49:], set(early)]
        came = sorted(len(x & set(s.source)) for x in its)
        enough = max(came[int(r.poor * len(came))], 1)
        s.enough = enough
        lead = {int(u): x for u, _, x in s.cue.count}
        near = min(lead[u] for u in s.source)
        k = len(s.source)
        args = (k, _i(s.source), _d([r.reach * r.threshold / enough] * k),
                _d([3.0 + lead[u] - near for u in s.source]), ct.c_double(s.lag))  # fmt: skip
        if self.lib.sim_rewire(self.ptr, s.unit, *args) < 0:
            raise RuntimeError("no room for links")

    def _alike(self, s: Spark, ear: set[int]) -> bool:
        if self.arm.rival in ("same", "best"):
            return ear == set(s.source)
        both = len(ear & set(s.source))
        return 2 * both > len(ear) and 2 * both > len(s.source)

    @staticmethod
    def _spoke(s: Spark, now: float) -> bool:
        return any(abs(at + s.lag - now) <= 8 for at in s.fired)

    def _hold(self, s: Spark, h: float) -> None:
        self.held[s.number] = h
        late = self.arm.later if h >= 0.5 else 0.0
        self.lib.sim_delay(self.ptr, s.unit, ct.c_double(s.lag + late))

    def _reap(self) -> None:
        super()._reap()
        living = {s.number: s for s in self.sparks}
        worn = float(np.exp(-1.0 / self.arm.ease_s))  # once a second
        for number, h in list(self.held.items()):
            if number not in living:
                del self.held[number]
                self.heard.pop(number, None)
            elif worn < 1.0:
                self._hold(living[number], h * worn)
