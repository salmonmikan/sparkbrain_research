"""A cue whose continuation changes and later changes back, and several ways to take it.

The field, its born units and the reading of memory are those of research/surprise-birth
(experiment 2's ``own``). New here: what a life does when a cue that already has a unit is
followed by something else.
"""

from __future__ import annotations

import ctypes as ct
import hashlib
import os
import sys
import tempfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
BIRTH_DIR = HERE.parents[1] / "surprise-birth" / "code"
sys.path.append(str(BIRTH_DIR))  # last, so that its run.py and judge.py never hide ours

import grow  # noqa: E402
from life import CURRENT, GAP, Birth, Life, Pair, Spark, draw, recall, told_apart  # noqa: E402

OWN = Birth(reach=1.4, fade=4.0, same="all")  # surprise-birth, experiment 2
RULE = grow.UseRule(idle=0.03, forget=0.25)  # its "slow" rule
GROUPS = ((0, 1, 2), (3, 4, 5))  # rows of ``pairs``: cue i -> old rest, cue i -> new rest


def _source() -> Path:
    """links.c with grow.c written into it, in the temp folder, named after what it holds (so
    grow.lib() compiles it anew when either changes)."""
    line = '#include "../../surprise-birth/code/grow.c"'
    text = (HERE / "links.c").read_text().replace(line, (BIRTH_DIR / "grow.c").read_text())
    name = f"sparkbrain-links-{hashlib.sha256(text.encode()).hexdigest()[:16]}"
    path = Path(tempfile.gettempdir()) / f"{name}.c"
    if not path.exists():
        part = path.with_suffix(f".{os.getpid()}")
        part.write_text(text)
        part.replace(path)
    return path


grow.SOURCE = _source()
# every reading uses the same 12 noises: draw each once (the library keeps 8)
grow.kicks = lru_cache(maxsize=16)(grow.kicks.__wrapped__)


@dataclass(frozen=True)
class Way:
    """What to do when a cue that has a unit is followed by something it does not announce."""

    birth: Birth = OWN
    one: str = ""
    # "": another unit is born | overwrite: the cue's one unit moves its links to what came,
    # by ``step`` of the way each time | add: it gets more links and keeps those it had
    step: float = 0.25
    doubt: float = 0.0  # a unit that fired and was wrong loses this share of its links ...
    floor: float = 0.3  # ... but never below this share of full strength
    hold: str = ""
    # a unit whose cue came and was followed by something else is held back, its links left as
    # they are; late: what it says comes ``later`` ms later | quiet: it does not fire
    each: float = 1.0  # one wrong adds this, one right takes it off; held from 0.5 on
    ends: tuple[float, float] = (0.0, 1.0)  # it goes no further than this
    ease_s: float = 300.0  # being held also wears off with time
    later: float = 7.0


class Turning(Life):
    def __init__(self, seed: int, way: Way, total_ms: int, topology: int) -> None:
        super().__init__(seed, way.birth, RULE, total_ms, topology)
        self.way = way
        self.share: dict[int, dict[int, float]] = {}  # one: unit -> place's unit -> 0..1
        self.held: dict[int, float] = {}  # hold: unit -> 0..1

    def touch(self, places: tuple[int, ...], label: str) -> dict[str, Any]:
        t = self.g.t + 2
        early = [u for a, u in self.felt if t - 42 <= a <= t - 10]
        ev = super().touch(places, label)
        units = self.row[list(places)]
        if len(early) >= 2 and self.way.hold:
            self.judge(early, units)
        if len(early) < 2 or ev["born"]:
            return ev
        for spark in list(self.at.values()):
            if self.shares(spark.source, early):
                if self.way.one:
                    self.revise(spark, units)
                elif self.way.doubt and not self.shares(spark.target, units):
                    self.weaken(spark, t - 2)
        return ev

    def judge(self, early: list[int], units: np.ndarray) -> None:
        """Every unit of this cue was right or wrong just now, whether or not it fired."""
        for spark in self.at.values():
            if self.shares(spark.source, early):
                by = -self.way.each if self.shares(spark.target, units) else self.way.each
                self.keep_back(
                    spark, float(np.clip(self.held.get(spark.unit, 0.0) + by, *self.way.ends))
                )

    def keep_back(self, spark: Spark, h: float) -> None:
        was, self.held[spark.unit] = self.held.get(spark.unit, 0.0) >= 0.5, h
        if (h >= 0.5) != was:
            self.hinder(spark, h >= 0.5)

    def hinder(self, spark: Spark, on: bool) -> None:
        g, b = self.g, self.birth
        if self.way.hold == "late":
            delay = float(spark.delay[0]) + self.way.later * on
            g.lib.sim_delay(g.ptr, spark.unit, ct.c_double(delay))
        else:
            g.retune(spark.unit, 100.0 if on else b.threshold, b.fade, 1.0)

    def read(self, cues: list[Any], tries: int, seed: int, lift: bool = False) -> np.ndarray:
        """``recall``, split in two: (cue, place, 0 = by the time the rest is due, 1 = after).
        ``lift``: as if no unit were held back."""
        held = [self.at[u] for u, h in self.held.items() if h >= 0.5] if lift else []
        for spark in held:
            self.hinder(spark, False)
        out = np.zeros((len(cues), 16, 2))
        for k in range(tries):
            noise = int(np.random.SeedSequence([seed, k]).generate_state(1)[0])
            for i, cue in enumerate(cues):
                twin = self.g.frozen(noise, 240)
                twin.run(200)
                twin.inject([(0, r, CURRENT) for r in cue])
                twin.run(GAP - 6)
                for part, ms in enumerate((9, 7)):
                    _, u, _ = twin.run(ms)
                    out[i, :, part] += [(u == x).sum() for x in twin.receptors]
        for spark in held:
            self.hinder(spark, True)
        return out / tries

    def announced(self, units: np.ndarray) -> np.ndarray:
        if not self.way.one:
            return super().announced(units)
        g, g.hit = self.g, lambda *_: None  # type: ignore[method-assign]
        try:  # ``revise`` does the strengthening
            return super().announced(units)
        finally:
            del g.hit

    def bear(self, label: str, units: np.ndarray) -> bool:
        if self.way.one:
            t = self.g.t
            early = [u for a, u in self.felt if t - 42 <= a <= t - 10]
            if any(self.shares(s.source, early) for s in self.at.values()):
                return False
        return super().bear(label, units)

    def link(self, unit: int, to: int, full: float, w: float, delay: float, used: int) -> None:
        d = ct.c_double
        got = self.g.lib.sim_link(self.g.ptr, unit, int(to), d(full), d(w), d(delay), used)
        if got < 0:
            raise RuntimeError("no room for another link")

    def weights(self, unit: int) -> dict[int, float]:
        s = self.g.state()
        mine = s["src"] == unit
        return dict(zip(s["dst"][mine].tolist(), s["w"][mine].tolist(), strict=True))

    def revise(self, spark: Spark, units: np.ndarray) -> None:
        full, step = self.birth.push, self.way.step
        share = self.share.setdefault(spark.unit, dict.fromkeys(spark.target.tolist(), 1.0))
        now, delay = self.weights(spark.unit), float(spark.delay[0])
        for u in units.tolist():
            if self.way.one == "add":
                share[u] = 1.0
            else:
                share[u] = share.get(u, 0.0) + step * (1.0 - share.get(u, 0.0))
            self.link(spark.unit, u, full * share[u], full * share[u], delay, 1)
        if self.way.one == "overwrite":
            for u in set(share) - set(units.tolist()):
                share[u] *= 1.0 - step
                self.link(spark.unit, u, full * share[u], now[u] * (1.0 - step), delay, 0)
        spark.target = np.array(list(share), int)
        spark.delay = np.full(len(share), delay)

    def weaken(self, spark: Spark, now: int) -> None:
        if not any(abs(t + spark.delay[0] - now) <= 8 for t in spark.fired[-20:]):
            return
        full = self.birth.push
        for u, w in self.weights(spark.unit).items():
            less = max(w * (1.0 - self.way.doubt), min(w, self.way.floor * full))
            self.link(spark.unit, u, full, less, float(spark.delay[0]), 0)

    def reap(self) -> None:
        before = set(self.at)
        super().reap()
        for unit in before - set(self.at):
            self.share.pop(unit, None)
            self.held.pop(unit, None)
        worn = float(np.exp(-1.0 / self.way.ease_s))  # reap comes once a second
        for unit, h in list(self.held.items()):
            self.keep_back(self.at[unit], h * worn)


def stimuli(seed: int) -> list[Pair]:
    """Three cues, each with an old rest (rows 0-2) and a new one (rows 3-5)."""
    rng = np.random.default_rng([seed, 21])
    halves = rng.permutation(16).reshape(2, 8)
    cues, rests = draw(rng, halves[0], 3), draw(rng, halves[1], 6)
    return [(cues[i % 3], rests[i]) for i in range(6)]


Rows = tuple[int, ...]


def lead(hits: np.ndarray, pairs: list[Pair], over: Rows, under: Rows) -> float:
    """Which of a cue's two rests comes more, once how easily each fires after the other cues
    is taken out: share of the cues where ``over`` wins. 0.5 = no telling."""
    n = len(over)

    def gain(rows: Rows, i: int) -> float:
        came = [hits[k, list(pairs[rows[i]][1])].mean() for k in range(n)]
        return came[i] - float(np.mean([c for k, c in enumerate(came) if k != i]))

    d = [gain(over, i) - gain(under, i) for i in range(n)]
    return float(np.mean([1.0 if x > 1e-9 else 0.5 if x > -1e-9 else 0.0 for x in d]))


__all__ = ["GAP", "GROUPS", "OWN", "Life", "Pair", "Turning", "Way", "lead", "recall", "stimuli",
           "told_apart"]  # fmt: skip
