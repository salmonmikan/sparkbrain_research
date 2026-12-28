"""The field living on, with touches cutting in, and units born by one of several rules.

A stimulus here is a pair of touches: three places (the cue), then three others 24 ms later
(what follows). The rules below know nothing of pairs: they see touches arriving and spikes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
from grow import Growing, UseRule

GAP = 24  # ms from the cue to what follows
CURRENT = 3.0  # 1.2, the runtime's usual touch, often fails to fire a place in a busy field
SPLIT = 128  # units from here on were born
FEW = 3  # links in, links out
Pair = tuple[tuple[int, ...], tuple[int, ...]]


@dataclass(frozen=True)
class Birth:
    """When a unit is born, what it is wired to, and how strongly."""

    when: str = "surprise"
    # never | surprise: a touch no born unit announced | push: the field was not already
    # pushing the touched places | unfamiliar: a firing pattern unlike any before |
    # every: every touch | picked: the touches numbered in ``at`` | moment: the times in
    # ``at``, whatever is going on
    line: float = 0.5  # surprise above this: born
    at: tuple[int, ...] = ()
    wire: str = "before"
    # before: places touched 8-40 ms ago -> the places touched now |
    # active: units firing then -> units firing now | now: units firing now -> themselves |
    # random: any units, the same delays
    few: int = FEW  # active / now: this many units at most, 0 = all of them
    threshold: float = 0.8
    reach: float = 2.0  # all links in together, times the threshold
    fade: float = 18.0  # ms a push lasts in it; short = its inputs must come together
    push: float = 3.0  # weight of each link out: as strong as the field's own links can grow
    homeo: bool = False  # also gets the field's threshold regulation and noise
    apart: bool = True  # links out stand next to the target's own incoming total
    keep: str = "hit"  # hit: used = most of what it announced came | fire: used = fired together
    wait: int = 100  # ms between births
    known: float = 0.4  # a link announces while it is at least this share of ``push``
    twin: bool = False  # born even if a living unit already joins the same two touches
    same: str = "most"
    # a living unit joins the same two touches if it shares most: more than half of its places
    # on each side | all: every place (of those that fired; both sides)
    once: bool = False  # never twins, whatever ``when`` is; a pick that would be one waits
    owe: bool = False  # picked: a pick that could not give birth is made up at the next touch
    die: float = 0.1  # the unit goes when its strongest link out is below this share


@dataclass
class Spark:
    unit: int
    t: int
    source: np.ndarray
    target: np.ndarray
    delay: np.ndarray
    label: str
    fired: list[float] = field(default_factory=list)
    died: int | None = None


class Life:
    def __init__(self, seed: int, birth: Birth, rule: UseRule | None, total_ms: int,
                 topology: int = 41) -> None:  # fmt: skip
        self.birth = birth
        self.g = Growing(seed, total_ms, rule, topology_seed=topology)
        self.g.keep_by_hits(birth.keep == "hit")
        self.rng = np.random.default_rng([seed, 0xB1])
        self.row = np.array(self.g.receptors)
        self.sparks: list[Spark] = []
        self.at: dict[int, Spark] = {}  # slot -> who lives there now
        self.last_birth = -(10**9)
        self.recent: list[tuple[float, int]] = []
        self.felt: list[tuple[float, int]] = []  # touched places that fired at the touch
        self.touches: list[dict[str, Any]] = []
        self.seen: list[np.ndarray] = []  # firing patterns kept by ``unfamiliar``
        self.rate: list[int] = []  # spikes of the field's own units per 100 ms
        self.alive: list[int] = []  # born units alive, per second
        self.moments = sorted(birth.at) if birth.when == "moment" else []
        self._bin = 0
        self.owed = 0  # picked with ``once`` or ``owe``: births still to come

    # -- time ----------------------------------------------------------------

    def run(self, ms: int) -> None:
        end = self.g.t + ms
        while self.g.t < end:
            step = min(end - self.g.t, 100 - self.g.t % 100)
            if self.moments:
                step = min(step, max(1, self.moments[0] - self.g.t))
            t, u, _ = self.g.run(step)
            own = u < SPLIT
            self._bin += int(own.sum())
            for a, b in zip(t[~own], u[~own], strict=True):
                self.at[int(b)].fired.append(float(a))
            self.recent += zip(t[own].tolist(), u[own].tolist(), strict=True)
            self.recent = [r for r in self.recent if r[0] > self.g.t - 60]
            if self.g.t % 100 == 0:
                self.rate.append(self._bin)
                self._bin = 0
            if self.g.t % 1000 == 0:
                self.reap()
                self.alive.append(len(self.at))
            if self.moments and self.g.t >= self.moments[0]:
                if self.bear("moment", np.empty(0, int)):
                    self.moments.pop(0)
                else:  # nothing to wire it to: the same number, so try again a moment later
                    self.moments[0] = self.g.t + 5

    def reap(self) -> None:
        if not self.at or self.birth.die <= 0:
            return
        s = self.g.state()
        for unit, spark in list(self.at.items()):
            if s["w"][s["src"] == unit].max(initial=0.0) < self.birth.die * self.birth.push:
                self.g.death(unit)
                spark.died = self.g.t
                del self.at[unit]

    # -- touches ---------------------------------------------------------------

    def touch(self, places: tuple[int, ...], label: str) -> dict[str, Any]:
        """Input arrives now. Returns after 2 ms."""
        g, b = self.g, self.birth
        now, units = g.t, self.row[list(places)]
        push = g.pushed()[self.row]
        here = np.isin(self.row, units)
        ev: dict[str, Any] = {
            "t": now,
            "label": label,
            "surprise": float(1.0 - self.announced(units).mean()),
            # the field's own push on the touched places, against the other places
            "push": float((push[~here].mean() - push[here].mean()) / (push.std() + 1e-9)),
            "born": False,
        }
        g.inject([(0, r, CURRENT) for r in places])
        self.run(2)
        fired = {u: t for t, u in self.recent if t >= now}
        self.felt = [(t, u) for t, u in self.felt if t > now - 100]
        self.felt += [(fired[u], u) for u in units.tolist() if u in fired]
        ev["burst"] = sum(1 for t, _ in self.recent if t > g.t - 5)
        pattern = np.bincount([u for t, u in self.recent if t > g.t - 10], minlength=SPLIT)
        pattern = pattern / (np.linalg.norm(pattern) + 1e-9)
        like = max((float(pattern @ p) for p in self.seen), default=0.0)
        ev["unfamiliar"] = 1.0 - like
        if ev["unfamiliar"] > 0.5:
            self.seen.append(pattern)
        number = len(self.touches)
        if b.when in ("surprise", "push", "unfamiliar"):
            go = ev[b.when] > b.line
        else:
            go = b.when == "every" or (b.when == "picked" and number in b.at)
        if b.when == "picked" and (b.once or b.owe):
            self.owed += b.at.count(number)
            go = self.owed > 0
        self.touches.append(ev)
        if go and now - self.last_birth >= b.wait:
            ev["born"] = self.bear(label, units)
            self.owed -= ev["born"]
        return ev

    def announced(self, units: np.ndarray) -> np.ndarray:
        """Which of these places did a born unit say would be touched about now? (Being right
        is what keeps a born unit.)"""
        said, now = np.zeros(len(units), bool), self.g.t
        firing = [s for s in self.at.values() if s.fired and s.fired[-1] > now - 60]
        if firing:
            s = self.g.state()
        for spark in firing:
            mine = s["src"] == spark.unit
            weight = dict(zip(s["dst"][mine].tolist(), s["w"][mine].tolist(), strict=True))
            right = [
                u
                for u, delay in zip(spark.target.tolist(), spark.delay.tolist(), strict=True)
                if u in units
                and weight.get(u, 0.0) >= self.birth.known * self.birth.push
                and any(abs(t + delay - now) <= 8 for t in spark.fired[-20:])
            ]
            said |= np.isin(units, right)
            if 2 * len(right) > len(spark.target) and self.birth.keep == "hit":
                self.g.hit(spark.unit, right)
        return said

    # -- birth -------------------------------------------------------------------

    def _some(self, spikes: dict[int, float]) -> dict[int, float]:
        keep = sorted(spikes)
        if self.birth.few and len(keep) > self.birth.few:
            keep = sorted(self.rng.choice(keep, self.birth.few, replace=False).tolist())
        return {u: spikes[u] for u in keep}

    def shares(self, its: np.ndarray, now: Any) -> bool:
        n = int(np.isin(its, now).sum())
        return n == min(len(its), len(now)) if self.birth.same == "all" else 2 * n > len(its)

    def bear(self, label: str, units: np.ndarray) -> bool:
        b, g = self.birth, self.g
        t = g.t
        if b.when == "moment" or b.wire in ("active", "now"):
            late = self._some({u: a for a, u in self.recent if a > t - 4})
            early = late
            if b.wire != "now":
                early = self._some({u: a for a, u in self.recent if t - 30 < a <= t - 20})
            target = np.array(list(late), int)
        elif b.wire == "random":
            pool = np.nonzero(g.excitatory)[0]
            early = {int(u): t - 2.0 - GAP for u in self.rng.choice(pool, FEW, replace=False)}
            target = self.rng.choice(pool, FEW, replace=False)
        else:
            early = {u: a for a, u in self.felt if t - 42 <= a <= t - 10}
            target = units
        # one unit in and two units in cannot be told from noise; nothing before, no birth
        if len(early) < 2 or not len(target):
            return False
        if b.once or (b.when in ("surprise", "push", "unfamiliar") and not b.twin):
            # it was there and did not fire this time: use it, do not make another
            same = [
                s
                for s in self.at.values()
                if self.shares(s.source, list(early)) and self.shares(s.target, target)
            ]
            for s in same:
                g.hit(s.unit, s.target[np.isin(s.target, target)])
            if same:
                return False
        source, when = np.array(list(early), int), np.array(list(early.values()))
        # inputs arrive together 3 ms after the last of them; what it says arrives as late
        # after that as the touch did (the field's own longest delay is 22.7 ms)
        lag = float(np.clip(t - 2 - (when.max() + 4.0), 2.5, 22.0))
        weight = np.full(len(source), b.reach * b.threshold / len(source))
        delay = np.full(len(target), lag)
        unit = g.birth((source, weight, 3.0 + when.max() - when),
                       (target, np.full(len(target), b.push), delay),
                       threshold=b.threshold, homeo=b.homeo, apart=b.apart,
                       fade=b.fade)  # fmt: skip
        if unit < 0:
            return False
        spark = Spark(unit, t, source, target, delay, label)
        self.sparks.append(spark)
        self.at[unit] = spark
        self.last_birth = t
        return True


# -- stimuli and reading memory -----------------------------------------------------


def draw(rng: np.random.Generator, half: np.ndarray, count: int) -> list[tuple[int, ...]]:
    """Threes out of eight places, no two sharing more than one."""
    while True:
        got: list[tuple[int, ...]] = []
        for _ in range(200):
            x = tuple(sorted(int(r) for r in rng.choice(half, FEW, replace=False)))
            if all(len(set(x) & set(y)) <= 1 for y in got):
                got.append(x)
            if len(got) == count:
                return got


def recall(g: Growing, cues: list[tuple[int, ...]], tries: int, seed: int) -> np.ndarray:
    """Touch only the cue, on a frozen copy with other noise: spikes of each of the 16 places
    around the time the rest would have come. (cue, place), mean over tries."""
    out = np.zeros((len(cues), 16))
    for k in range(tries):
        noise = int(np.random.SeedSequence([seed, k]).generate_state(1)[0])
        for i, cue in enumerate(cues):
            twin = g.frozen(noise, 240)
            twin.run(200)
            twin.inject([(0, r, CURRENT) for r in cue])
            twin.run(GAP - 6)
            _, u, _ = twin.run(16)
            out[i] += [(u == x).sum() for x in g.receptors]
    return out / tries


def compare(d: float) -> float:
    return 1.0 if d > 1e-9 else 0.5 if d > -1e-9 else 0.0


def told_apart(hits: np.ndarray, pairs: list[Pair], group: tuple[int, ...]) -> float:
    """Does what follows come more after its own cue than after another cue of the group, once
    how easily each cue and each place fires is taken out? Mean over the couples of the
    group; 0.5 = not remembered. ``hits`` has one row per pair of ``pairs``."""
    came = np.array([[hits[i, list(pairs[j][1])].mean() for j in group] for i in group])
    n = len(group)
    return float(np.mean([compare(came[i, i] + came[j, j] - came[i, j] - came[j, i])
                          for i in range(n) for j in range(i)]))  # fmt: skip


def beats(hits: np.ndarray, pairs: list[Pair], ask: int, others: tuple[int, ...]) -> float:
    """The same for one pair whose cue also belongs to another: share of the other cues after
    which its places fire less."""
    came = hits[:, list(pairs[ask][1])].mean(axis=1)
    return float(np.mean([compare(came[ask] - came[k]) for k in others]))
