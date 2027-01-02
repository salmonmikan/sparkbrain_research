"""A field that has been in use for hours: every ten minutes three cues come with their rests
for two minutes, and the rest of the time it is alone. What it can still take in, keep and
relearn is tried on copies; the field itself never hears of it."""

from __future__ import annotations

import copy
import importlib
from dataclasses import dataclass, replace
from typing import Any

import numpy as np
import pair
import shared
from families import births, hush, turn

order, relay = pair.order, pair.relay
BLOCK_MS, BUSY_MS, HOUR = 600_000, 120_000, 3_600_000
CYCLES, ROUNDS, TRIES = 20, 16, 12
ENOUGH = 16  # times right, and a born unit is as well kept as it will ever be
WAYS = ("LMR", "RML")
ALERT = 0.8  # the threshold a born unit is born with
STEP, NEXT = 22, 450  # ms between the touches of an order, and to its next round
ENDS = (("L", "R"), ("R", "L"))


def twin(life: Any) -> Any:
    """A copy that goes on living, and learning, as this one would."""
    g = object.__new__(type(life.g))
    g.__dict__.update(life.g.__dict__)
    g.ptr = births.ct.c_void_p(g.lib.sim_clone(life.g.ptr))
    same = {id(x): x for x in (life.way, life.birth)}
    same |= {id(x): x[:] for x in (life.rate, life.alive)}  # only numbers, and many
    return copy.deepcopy(life, {id(life.g): g} | same)


def trim(life: Any) -> None:
    """Drop what a life only keeps for who wants to look back: nothing it does hangs on it, and
    after hours every copy would carry it along."""
    life.touches, life.seen, life.sparks = [], [], []
    for spark in life.at.values():
        del spark.fired[:-60]


def bare(life: Any) -> Any:
    """A copy without its born units."""
    other = twin(life)
    for unit in list(other.at):
        other.g.death(unit)
    other.at, other.held = {}, {}
    return other


@dataclass(frozen=True)
class Form:
    """A pair.Arm, and what lets a used field take in new things."""

    arm: pair.Arm
    home: bool = False
    use_tau_s: float = 0.0
    back: bool = False
    whom: str = "all"  # what a born unit quiets, see hush.py; "": nothing
    grows: bool = True  # links appear between the field's own units
    whole: bool = False  # what a born unit listens to doesn't fade, see shared.whole
    calm_s: float = 0.0  # for so long after an input born units only answer, see shared.calm
    pace: float = 0.0  # Hz a born unit's threshold aims at, see shared.pace; 0: the field's
    meek: bool = False  # alone, a born unit quiets nobody, see shared.meek
    lives_h: float = 0.0  # how long a born unit lives that was right ENOUGH times, see shared
    early: int = 0  # a touched place that had fired up to so many ms before was felt too
    listens: bool = False  # one born unit per rest and what its cues share, see listen.py
    wait_ms: float = 0.0  # times the part it didn't hear, before such a unit speaks
    alone: bool = False  # and no other is born for a rest while its cues share a place
    lets_off: bool = False  # not wrong when the cue may have been another's that was right
    shy: bool = False  # held back, it is silent if one with the same ears spoke first


class Early(hush.Hush):
    """A place that fires because a born unit announced its touch can't fire again when the
    touch comes, so for births it was not felt, and nothing is born that goes on from there."""

    early = 0
    alone = False
    lets_off = False
    shy = False

    def hinder(self, spark: Any, on: bool) -> None:
        super().hinder(spark, on)
        if self.shy:
            self.g.shy(spark.unit, self.way.later * on)

    def touch(self, places: tuple[int, ...], label: str) -> dict[str, Any]:
        t = self.g.t
        ev = super().touch(places, label)
        units = set(self.row[list(places)].tolist()) - {u for a, u in self.felt if a >= t}
        soon = {u for a, u in self.recent if t - self.early <= a < t}
        self.felt += [(t + 1, u) for u in sorted(units & soon)]
        return ev


def born(seed: int, topology: int, form: Form, hours: float) -> Any:
    way = replace(pair.sparks(form.arm), whom=form.whom, hush=6.0 * bool(form.whom))
    make = importlib.import_module("listen").Listen if form.listens else Early
    life = shared.in_shared(make, 1_000_000 + seed, way, int(hours * HOUR) + BLOCK_MS, topology)
    life.g.counted(form.arm.counted)
    life.g.reopen(form.home, form.use_tau_s * 1000, form.back)
    if not form.grows:
        life.g.no_growth()
    life.g.whole(form.whole)
    life.g.calm(form.calm_s * 1000, ALERT)
    life.g.pace(form.pace)
    life.g.meek(form.meek)
    if form.lives_h:
        life.g.lasting(form.lives_h * HOUR, ENOUGH)
    life.g.race(form.wait_ms)
    life.early = form.early
    life.alone = form.alone
    life.lets_off = form.lets_off
    life.shy = form.shy
    return life


class Used:
    """One wiring, one life. ``touched``: an order comes as three touches, which born units can
    hear of, and is read in the field itself; else it is poked in, and read from its links."""

    def __init__(self, seed: int, topology: int, form: Form, owner: Any, who: list[int],
                 touched: bool = False):  # fmt: skip
        self.seed, self.topology, self.form, self.owner, self.who = seed, topology, form, owner, who
        self.touched = touched
        self.sets = [turn.stimuli(1_000_000 * k + seed) for k in range(3)]  # 0: everyday

    def comes(self, life: Any, cue: tuple[int, ...]) -> tuple[int, ...]:
        """What of a cue, or of the first touch of an order, comes this time."""
        return cue

    def part(self, cue: tuple[int, ...], away: int) -> tuple[int, ...]:
        """What is touched to read it when place number ``away`` isn't."""
        return tuple(p for i, p in enumerate(cue) if i != away)

    def rounds(self, life: Any, which: int, new: bool, rounds: int, ms: int, tag: int) -> None:
        """``rounds`` rounds of a set, or as many as fit into ``ms``."""
        rng = np.random.default_rng([self.seed, 43, which, tag])
        end = life.g.t + ms
        for _ in range(rounds):
            for c in rng.permutation(3).tolist():
                wait = int(rng.integers(900, 1500))
                if ms and life.g.t + turn.GAP + wait > end:
                    return life.run(end - life.g.t)
                cue, rest = self.sets[which][c + 3 * new]
                life.touch(self.comes(life, cue), "cue")
                life.run(turn.GAP - 2)
                life.touch(rest, "rest")
                life.run(wait)

    def everyday(self, life: Any, blocks: int, new: bool = False) -> None:
        for _ in range(blocks):
            self.rounds(life, 0, new, 10**6, BUSY_MS, life.g.t // BLOCK_MS)
            life.run(BLOCK_MS - BUSY_MS)

    def also(self, life: Any, hour: int) -> dict[str, Any]:
        """Whatever else is read of the life at this hour."""
        return {}

    def teach(self, life: Any, way: str, which: int) -> None:
        self.order(life, way)
        self.rounds(life, which, False, ROUNDS, 0, 99)

    def order(self, life: Any, way: str) -> None:
        for _ in range(CYCLES * self.touched):
            for k, p in enumerate(way):
                places = tuple(order.PLACES[p])
                life.touch(self.comes(life, places) if k == 0 else places, "order")
                life.run(STEP if k < 2 else NEXT)
        for pokes in () if self.touched else relay.cycles(way, self.seed, CYCLES):
            life.g.inject(pokes)
            life.run(order.EVERY_MS)
        life.run(order.REST_MS)

    # ---- reading, always on copies

    def runs(self, life: Any) -> list[float]:
        return pair.runs_on(life.g, self.seed, self.topology, self.owner, self.who)

    def goes(self, life: Any, tries: int = 24, away: int = -1) -> dict[str, list[float]]:
        """One end is touched, on a frozen copy: share of tries in which 3 of the 4 places
        of the middle fire 10-40 ms later, and then 3 of the 4 of the other end (30-75 ms).
        ``away``: this place of the end isn't touched."""
        on = np.zeros((2, 2, tries))
        for k in range(tries):
            noise = int(np.random.SeedSequence([self.seed, k, 77]).generate_state(1)[0])
            for i, (first, last) in enumerate(ENDS):
                g = life.g.frozen(noise, 400)
                g.run(200)
                come = self.part(tuple(order.PLACES[first]), away)
                g.inject([(0, r, turn.CURRENT) for r in come])
                t, u, _ = g.run(80)
                for j, (p, lo, hi) in enumerate((("M", 210, 240), (last, 230, 275))):
                    now = u[(t >= lo) & (t < hi)]
                    on[j, i, k] = np.isin(life.row[list(order.PLACES[p])], now).sum() >= 3
        return {"middle": on[0].mean(1).tolist(), "runs_on": (on[0] * on[1]).mean(1).tolist()}

    def look(self, life: Any, which: int) -> dict[str, Any]:
        ran = {"runs_on": self.runs(life)}
        if self.touched:
            ran = self.goes(life) | {"links": ran["runs_on"]}
        return ran | self.brings(life, which)

    def brings(self, life: Any, which: int, away: int = -1) -> dict[str, float]:
        """How much more a cue's own rest fires than the other cues' rests, less the same
        without born units; ``old`` and ``new`` for the two rests a cue can have. ``away``:
        this place of each cue isn't touched."""
        pairs = self.sets[which]
        cues = [self.part(p[0], away) for p in pairs[:3]]
        out = {}
        for name, x in (("", life), ("bare_", bare(life))):
            hits = x.read(cues, TRIES, self.seed).sum(2)
            for k, rows in (("old", (0, 1, 2)), ("new", (3, 4, 5))):
                m = np.array([[hits[i, list(pairs[r][1])].mean() for r in rows] for i in range(3)])
                out[name + k] = float(np.diag(m).mean() - (m.sum() - np.trace(m)) / 6)
        out["sparks"] = len(life.at)
        return out


def field(life: Any) -> dict[str, float]:
    """The whole life so far: the lowest and highest ten minutes, and the fullest 200 ms (spikes
    per unit and second); and what the field's own links and the born units are like now."""
    s = life.g.more()
    own = (s["src"] >= 0) & (s["src"] < life.g.n) & (s["dst"] < life.g.n) & (s["w0"] > 0)
    rate = np.array(life.rate) / life.g.n * 10
    tens = rate[: len(rate) // 6000 * 6000].reshape(-1, 6000).mean(1)
    return {
        "hz_low": float(tens.min()), "hz_high": float(tens.max()),
        "fullest": float((rate[1:] + rate[:-1]).max() / 2),
        "grown": len(life.g.learned()[1]), "use": float(s["use"][own].mean()),
        "sparks": len(life.at),
    }  # fmt: skip
