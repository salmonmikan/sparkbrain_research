"""Stimuli that come back a little different, and born units that may or may not mind.

The field, the rule for being born and the way units die are those of research/surprise-birth
(imported, not copied). New here: how a stimulus is altered, two more ways of wiring a born
unit (``Fan``), and a reading of memory that asks *what* came, not only which came more.
"""

from __future__ import annotations

import ctypes as ct
import itertools
import sys
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np

# last on the path: surprise-birth has an exp2.py, a judge.py and so on, too, and ours come first
sys.path.append(str(Path(__file__).resolve().parents[2] / "surprise-birth" / "code"))

import grow  # noqa: E402

grow.SPARE_LINKS = grow.SPARE * 128  # units that hold each other back need many more links

from grow import Growing, UseRule  # noqa: E402
from life import CURRENT, GAP, SPLIT, Birth, Life  # noqa: E402

PLACES = 16
Places = tuple[int, ...]


@dataclass(frozen=True)
class Fan:
    """What a born unit gets besides one link from each place of its cue."""

    side: float = 0.0  # links from the places next to those of the cue, as a share of a link
    echo: float = 0.0  # every link in arrives a second time this many ms later; 0 = once
    rival: float = 0.0  # a born unit that fires holds the others back: this times threshold


class Fanned(Growing):
    """The field, giving each born unit the links of a ``Fan``."""

    fan = Fan()

    def birth(self, inp: Any, out: Any, **how: Any) -> int:
        f = self.fan
        unit, weight, delay = (np.asarray(x) for x in inp)
        if f.side:
            row = {u: i for i, u in enumerate(self.receptors)}
            more: dict[int, tuple[float, float]] = {}
            for u, w, d in zip(unit.tolist(), weight.tolist(), delay.tolist(), strict=True):
                for i in (row.get(u, -9) - 1, row.get(u, -9) + 1):
                    if 0 <= i < PLACES and self.receptors[i] not in unit:
                        more[self.receptors[i]] = (w * f.side, d)
            unit = np.concatenate([unit, np.array(list(more), int)])
            weight = np.concatenate([weight, [w for w, _ in more.values()]])
            delay = np.concatenate([delay, [d for _, d in more.values()]])
        if f.echo:
            unit, weight = np.tile(unit, 2), np.tile(weight, 2)
            delay = np.concatenate([delay, delay + f.echo])
        to, push, late = (np.asarray(x) for x in out)
        if f.rival:
            others = self.held(np.asarray(inp[0]))
            hold = np.full(len(others), -f.rival * how["threshold"])
            unit, to = np.concatenate([unit, others]), np.concatenate([to, others])
            weight, push = np.concatenate([weight, hold]), np.concatenate([push, hold])
            delay = np.concatenate([delay, np.ones(len(others))])
            late = np.concatenate([late, np.ones(len(others))])
        return super().birth((unit, weight, delay), (to, push, late), **how)

    def held(self, cue: np.ndarray) -> np.ndarray:
        """Which born units and the new one, whose cue this is, hold each other back: all."""
        return np.nonzero(self.state()["alive"][SPLIT:])[0] + SPLIT


@dataclass(frozen=True)
class Touch:
    """One coming of a cue: which places, when each is touched (ms), how hard."""

    places: Places
    at: tuple[float, ...]
    current: float = CURRENT

    @property
    def span(self) -> int:
        return int(max(self.at, default=0))


def clean(places: Places) -> Touch:
    return Touch(tuple(places), (0.0,) * len(places))


def alter(kind: str, cue: Places, rng: np.random.Generator) -> Touch:
    """The cue, a little different."""
    c = list(cue)
    if kind == "clean":
        return clean(cue)
    if kind.startswith("drop"):
        keep = rng.permutation(3)[: 3 - int(kind[4:])]
        return clean(tuple(c[i] for i in sorted(keep)))
    if kind.startswith("shift"):
        n = int(kind[5:])
        while True:  # the same way for all that move, as if the whole had slid
            way, who = int(rng.choice([-1, 1])), rng.permutation(3)[:n].tolist()
            got = [p + way if i in who else p for i, p in enumerate(c)]
            if n == 3 and not (0 <= min(c) - 1 or max(c) + 1 < PLACES):
                return clean(cue)
            if min(got) >= 0 and max(got) < PLACES and len(set(got)) == 3:
                return clean(tuple(got))
    if kind == "far1":  # one place somewhere else altogether
        i = int(rng.integers(3))
        pool = [p for p in range(PLACES) if min(abs(p - q) for q in c) > 1]
        c[i] = int(rng.choice(pool))
        return clean(tuple(c))
    if kind.startswith("spread"):  # one place after another instead of all at once
        order = rng.permutation(3)
        return Touch(cue, tuple(float(k) * float(kind[6:]) for k in order))
    if kind.startswith("weak"):
        return Touch(cue, (0.0,) * 3, float(kind[4:]))
    raise ValueError(kind)


def on_or_next(x: Places, cue: Places) -> int:
    """How many places of ``x`` lie on a place of ``cue`` or next to one."""
    return sum(min(abs(p - q) for q in cue) <= 1 for p in x)


def different(x: Places, cue: Places) -> bool:
    return max(on_or_next(x, cue), on_or_next(cue, x)) <= 1


class Alike(Life):
    """A life whose cues can come altered."""

    def __init__(self, seed: int, birth: Birth, fan: Fan, rule: UseRule | None, total_ms: int,
                 topology: int = 41) -> None:  # fmt: skip
        super().__init__(seed, birth, rule, total_ms, topology)
        self.g.__class__ = Fanned
        self.g.fan = fan

    def feel(self, x: Touch, label: str) -> None:
        """A cue: like ``touch``, but its places may come one after another."""
        if x.span == 0 and x.current == CURRENT:
            self.touch(x.places, label)
            return
        g, now = self.g, self.g.t
        units = self.row[list(x.places)]
        surprise = float(1.0 - self.announced(units).mean())
        g.inject([(a, r, x.current) for a, r in zip(x.at, x.places, strict=True)])
        self.run(2 + x.span)
        fired: dict[int, float] = {}
        for t, u in self.recent:
            if t >= now:
                fired.setdefault(u, t)
        self.felt = [(t, u) for t, u in self.felt if t > now - 100]
        self.felt += [(fired[u], u) for u in units.tolist() if u in fired]
        self.touches.append({"t": now, "label": label, "surprise": surprise, "born": False})

    def give(self, x: Touch, rest: Places, label: str) -> None:
        self.feel(x, label + ":cue")
        self.run(GAP - 2 - x.span)
        self.touch(rest, label)


def clone(g: Growing) -> Growing:
    """The same field from here on, with the same noise."""
    twin = object.__new__(type(g))
    twin.__dict__.update(g.__dict__)
    twin.ptr = ct.c_void_p(g.lib.sim_clone(g.ptr))
    return twin


DUE = (22, 32)  # ms after the first place of a cue: when the rest would have come


def together(t: np.ndarray, u: np.ndarray, units: np.ndarray) -> bool:
    """Did at least two of these units fire within 1 ms of each other?"""
    mine = np.isin(u, units)
    t, u = t[mine], u[mine]
    return any(b != a and abs(y - x) <= 1.0 for x, a in zip(t, u, strict=True)
               for y, b in zip(t, u, strict=True))  # fmt: skip


def came(life: Life, asked: list[Touch], rests: list[Places], tries: int, seed: int) -> Any:
    """Touch only a cue, on frozen copies with other noise. (asked, rest) -> in how many tries
    that rest came: at least two of its three places fired together when it was due.

    The first answer is the plan's: DUE, whatever the cue. The second waits longer when the cue's
    places come one after another, by the time between the first and the last (for reference)."""
    hits = np.zeros((2, len(asked), len(rests)), int)
    row = np.array(life.g.receptors)
    units = [row[list(r)] for r in rests]
    for k in range(tries):
        noise = int(np.random.SeedSequence([seed, k]).generate_state(1)[0])
        base = life.g.frozen(noise, 300)
        base.run(200)
        for i, x in enumerate(asked):
            twin = clone(base)
            if x.places:
                twin.inject([(a, r, x.current) for a, r in zip(x.at, x.places, strict=True)])
            twin.run(DUE[0])
            t, u, _ = twin.run(DUE[1] - DUE[0])
            hits[0, i] += [together(t, u, r) for r in units]
            if x.span:
                t2, u2, _ = twin.run(x.span)
                t, u = np.concatenate([t, t2]), np.concatenate([u, u2])
            hits[1, i] += [together(t, u, r) for r in units]
    return hits


def world(rng: np.random.Generator) -> tuple[list[Places], list[Places], list[Places]]:
    """Four cues, what follows each, and up to eight cues that never come.

    Cues 0, 1 and 2 are different (at most one place of one lies on or next to the other).
    Cue 3 is a near twin of cue 2: two of three places are the same, what follows is not."""
    every = list(itertools.combinations(range(PLACES), 3))
    wide = [c for c in every if c[2] - c[0] < PLACES - 1]  # can slide at least one way
    while True:
        cues = [wide[i] for i in rng.permutation(len(wide))[:3]]
        if not all(different(a, b) for a, b in itertools.combinations(cues, 2)):
            continue
        twin = list(cues[2])
        pool = [p for p in range(PLACES) if min(abs(p - q) for q in twin) > 1]
        twin[int(rng.integers(3))] = int(rng.choice(pool))
        cues.append(tuple(sorted(twin)))
        if cues[3] not in wide or not all(different(cues[3], c) for c in cues[:2]):
            continue
        rests: list[Places] = []
        for i in rng.permutation(len(every)):
            r = every[i]
            if on_or_next(r, cues[len(rests)]) == 0 and all(
                len(set(r) & set(x)) <= 1 for x in rests + cues
            ):
                rests.append(r)
                if len(rests) == len(cues):
                    break
        foils = [c for c in every if all(different(c, x) for x in cues)]
        if len(rests) == len(cues) and len(foils) >= 4:
            return cues, rests, [foils[i] for i in rng.permutation(len(foils))[:8]]


BEFORE = Birth()  # surprise-birth, experiment 1
OWN = replace(BEFORE, reach=1.4, fade=4.0, same="all")  # surprise-birth, experiment 2
ALIKE = replace(BEFORE, reach=1.25, fade=4.0)
FAN = Fan(side=0.5, echo=3.0, rival=2.0)
