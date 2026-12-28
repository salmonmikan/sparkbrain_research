"""Surprise makes a Spark: units that are born, and die, while the field runs.

The rule of research/surprise-birth (#245, #251), as a ``LiveField`` mechanism. The field's
own units and connections are fixed when it is built. This adds units from the outside: a
*Spark* joins the places touched a moment ago to the places touched now, so that the next
time the first ones come, it announces the others. The program fixes only how a Spark comes
and goes; which ones there are depends on what the field has met.

A *touch* is the places one input reaches at the same moment (a stroke is 16 touches).

1. Surprise: the share of a touch's places that no Spark announced. A place counts as
   announced if a push from a Spark reaches it within 8 ms of the touch.
2. Birth: when more than ``line`` of a touch is a surprise and at least two places touched
   8-40 ms earlier fired, a Spark is born with links from those places and to the places
   touched now. If a living Spark already joins exactly these, it is used instead. Not more
   than one birth per ``wait_ms``, and never more than ``room`` Sparks at once.
3. Own cue only: a push lasts ``fade_ms`` in a Spark and all its inputs together are
   ``reach`` times its threshold, so it fires only if (nearly) all of them come together.
   With the field's 18 ms, any cue set every Spark off and old pairs were lost within 30
   minutes (C014-C023 of the theme).
4. Being right keeps it: when more than half of what a Spark announced was touched, those
   links are back at full strength and forgotten more slowly from then on. All links out
   fade with ``tau_ms * (1 + hold * times right)``; a Spark whose strongest link is below
   ``die`` of full strength is gone.

Sparks take part in the global inhibition (both ways) and tire like the field's units. They
get no noise and no threshold regulation, and the spikes ``step()`` returns are the field's
own only; ``fired`` has those of the Sparks.

``birth`` "surprise" lets Sparks be born; "off" (default) stops births, and Sparks already
there live on. ``mech.birth = "off"`` switches it while the field runs. As long as no Spark
was born, the field does exactly what it does without this mechanism.

The experiments ran it together with ``UsePlasticity(UseRule(idle=0.03, forget=0.25))`` and
touches of current 3.0 (``pair``); with both, it does what the theme's ``code/life.py`` does.
Known limits: the number of living Sparks still grew slowly after 60 minutes, 2 of 3 other
wirings missed one line each, and cues that come incomplete or late were not tested.

``settings_log`` and ``from_settings`` work as in ``UsePlasticity``: with the field's
``input_log`` they rebuild a run in which births were switched, also one that got this
mechanism only later (``add_mechanism``, or a snapshot made without it).
"""

from __future__ import annotations

import math
from collections import deque
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass, field
from typing import Any

from .live import AppliedInput, LiveField, Spikes

FADE_EVERY_MS = 50.0
REAP_EVERY_MS = 1000.0
REFRACTORY_MS = 3.0


def pair(
    cue: Iterable[int], after: Iterable[int], *, gap_ms: float = 24.0, current: float = 3.0
) -> list[tuple[float, int, float]]:
    """Some receptors, then others ``gap_ms`` later: what the experiments taught with. The
    current is higher than that of ``poke`` because 1.2 often fails to fire a busy field."""
    first = [(0.0, int(r), current) for r in cue]
    return first + [(float(gap_ms), int(r), current) for r in after]


@dataclass(frozen=True)
class BirthRule:
    line: float = 0.5  # surprise above this: born
    threshold: float = 0.8
    reach: float = 1.4  # all inputs together, times the threshold
    fade_ms: float = 4.0  # how long a push lasts in a Spark (18 in the field)
    push: float = 3.0  # full strength of a link out
    wait_ms: float = 100.0  # between births
    known: float = 0.4  # a link announces while it is at least this share of ``push``
    die: float = 0.1  # gone when the strongest link out is below this share of ``push``
    tau_ms: float = 20_000.0  # forgetting of links out (5000 at speed 0.25)
    hold: float = 1.0
    room: int = 256  # living Sparks at most


@dataclass
class Spark:
    number: int  # by order of birth
    born_ms: float
    source: list[int]  # units of the field
    target: list[int]
    delay: list[float]  # of each link in
    lag: float  # of the links out
    weight: list[float]  # of each link out
    use: list[float]  # how often each link out was right
    potential: float = 0.0
    tired: float = 0.0
    refractory_until: float = 0.0
    updated_ms: float = 0.0
    fired: list[float] = field(default_factory=list)  # the last 20
    coming: list[list[float]] = field(default_factory=list)  # [time, push] on their way


class SurpriseBirth:
    name = "surprise_birth"

    def __init__(self, rule: BirthRule | None = None, *, birth: str = "off") -> None:
        self._live: LiveField | None = None
        self.rule = rule or BirthRule()
        self.settings_log: list[dict[str, Any]] = []  # the first row holds every setting
        self._planned: list[dict[str, Any]] = []  # switches a replay still has to make
        self.inputs = 0
        self.birth = birth

    @classmethod
    def from_settings(cls, log: Iterable[dict[str, Any]]) -> SurpriseBirth:
        """A mechanism that starts with the first row of a ``settings_log`` and makes the
        later switches at the same field times. For ``replay``."""
        rows = [dict(row) for row in log]
        if not rows or rows[0]["t_ms"] != 0.0:
            raise ValueError("the settings log must start at field time 0")
        first = {k: v for k, v in rows[0].items() if k not in ("t_ms", "inputs")}
        mech = cls(birth=first.pop("birth"), rule=BirthRule(**first))
        mech._planned = rows[1:]
        return mech

    @property
    def birth(self) -> str:
        """Whether Sparks are born ("surprise") or not ("off"); can be set while running."""
        return self._birth

    @birth.setter
    def birth(self, value: str) -> None:
        if value not in ("off", "surprise"):
            raise ValueError("birth must be 'off' or 'surprise'")
        changed = value != getattr(self, "_birth", value)
        self._birth = value
        if changed and self._live is not None:
            when = {"t_ms": self._live.t, "inputs": self.inputs}
            self.settings_log.append(when | {"birth": value})

    def _make_planned_changes(self, live: LiveField) -> None:
        while self._planned:
            t, inputs = self._planned[0]["t_ms"], self._planned[0]["inputs"]
            if t > live.t or (t == live.t and inputs > self.inputs):
                return  # not yet, or an input of the same moment came first
            row = self._planned.pop(0)
            if row.get("attached"):
                self._start_afresh()
                self._birth = row["birth"]
                self.settings_log.append(dict(row))
            else:
                self.birth = row["birth"]

    def _start_afresh(self) -> None:
        self.touches: deque[dict[str, Any]] = deque()  # still to come or just come
        self.felt: list[tuple[float, int]] = []  # touched places that fired at the touch
        self.last_birth: float | None = None
        self.since_ms = 0.0

    # -- Mechanism ---------------------------------------------------------

    def attach(self, live: LiveField) -> None:
        self._live = live
        self.sparks: list[Spark] = []  # the living, oldest first
        self.born = 0  # so far, with those that are gone
        self.fired: list[tuple[float, int]] = []  # (time, number) in the last ms
        self._start_afresh()
        self.inputs = 0
        self._leaving: dict[int, list[tuple[Spark, float]]] = {}  # unit -> links into Sparks
        late = live.t > 0.0 or bool(live.input_log)
        start = {"birth": "off" if late else self.birth, **asdict(self.rule)}
        self.settings_log = [{"t_ms": 0.0, "inputs": 0} | start]
        if late:  # to a field that ran without it: until now it was as good as off
            self.inputs = len(live.input_log)
            now = {"t_ms": live.t, "inputs": self.inputs, "birth": self.birth}
            self.settings_log.append(now | {"attached": True})
        else:
            self._make_planned_changes(live)

    def on_input(self, live: LiveField, applied: AppliedInput) -> None:
        self.inputs += 1
        at: dict[float, list[int]] = {}
        for offset, receptor, current in applied.stimulus.schedule:
            unit = live.receptors[receptor]
            places = at.setdefault(applied.t_ms + offset, [])
            if current > 0 and unit not in places:
                places.append(unit)
        for t, places in at.items():
            if places:
                self.touches.append({"t_ms": t, "places": places, "surprise": None})
        self.touches = deque(sorted(self.touches, key=lambda x: x["t_ms"]))
        self._meet_touches(live)
        self._make_planned_changes(live)

    def after_step(self, live: LiveField, spikes: Spikes) -> None:
        self.fired = []
        if self.sparks:
            self._run_sparks(live)
            for t_ms, unit in spikes:
                for spark, delay in self._leaving.get(unit, ()):
                    push = self.rule.reach * self.rule.threshold / len(spark.source)
                    spark.coming.append([t_ms + delay, push])
            self._inhibit(live, len(spikes))
        self.since_ms += 1.0
        if self.since_ms >= FADE_EVERY_MS:
            r = self.rule
            for s in self.sparks:
                for i, use in enumerate(s.use):
                    s.weight[i] *= math.exp(-self.since_ms / (r.tau_ms * (1.0 + r.hold * use)))
            self.since_ms = 0.0
        if self.sparks and live.t % REAP_EVERY_MS == 0.0:
            least = self.rule.die * self.rule.push
            if any(max(s.weight) < least for s in self.sparks):
                self.sparks = [s for s in self.sparks if max(s.weight) >= least]
                self._index()
        if self.touches:
            self._meet_touches(live)
        if self._planned:  # last: a switch was made between this step and the next
            self._make_planned_changes(live)

    # -- the Sparks ----------------------------------------------------------

    def _index(self) -> None:
        self._leaving = {}
        for spark in self.sparks:
            for unit, delay in zip(spark.source, spark.delay, strict=True):
                self._leaving.setdefault(unit, []).append((spark, delay))

    def _run_sparks(self, live: LiveField) -> None:
        for s in self.sparks:
            due: dict[float, list[float]] = {}
            for t, push in s.coming:
                if t <= live.t:
                    due.setdefault(t, []).append(push)
            if not due:
                continue
            s.coming = [x for x in s.coming if x[0] > live.t]
            for t in sorted(due):
                if self._push(live, s, t, due[t]):
                    self.fired.append((t, s.number))
                    for unit, weight in zip(s.target, s.weight, strict=True):
                        live._arrival(t + s.lag, unit, weight, "b")
        self.fired.sort()

    def _push(self, live: LiveField, s: Spark, t: float, pushes: list[float]) -> bool:
        """The same as a unit of the field does with what arrives at one moment."""
        p, r = live.physics, self.rule
        gone = t - s.updated_ms
        s.potential *= math.exp(-gone / r.fade_ms)
        s.tired *= math.exp(-gone / p.fatigue_tau_ms)
        s.updated_ms = t
        net = sum(max(x, 0.0) for x in pushes) - sum(max(-x, 0.0) for x in pushes)
        if t < s.refractory_until:
            s.potential += min(net, 0.0)
            return False
        s.potential += net
        if s.potential + 1e-12 < r.threshold + max(s.tired, 0.0):
            return False
        s.potential = 0.0
        s.tired += p.fatigue_increment
        s.refractory_until = t + REFRACTORY_MS
        s.fired = [*s.fired[-19:], t]
        return True

    def _inhibit(self, live: LiveField, field_spikes: int) -> None:
        """Global inhibition counts the Sparks' spikes too, and reaches the Sparks."""
        p = live.physics
        if p.inhibition <= 0:
            return
        if self.fired:  # the field's own share is already on its way
            for unit in live.unit_ids:
                live._arrival(live.t + 1.0, unit, -p.inhibition * len(self.fired) / p.n_units, "i")
        if self.fired or field_spikes:
            push = -p.inhibition * (field_spikes + len(self.fired)) / p.n_units
            for s in self.sparks:
                s.coming.append([live.t + 1.0, push])

    # -- touches ---------------------------------------------------------------

    def _meet_touches(self, live: LiveField) -> None:
        for touch in self.touches:
            if touch["t_ms"] > live.t:
                break
            if touch["surprise"] is None:
                touch["surprise"] = self._surprise(touch["t_ms"], touch["places"])
        while self.touches and self.touches[0]["t_ms"] + 2.0 <= live.t:
            touch = self.touches.popleft()
            t, places = touch["t_ms"], touch["places"]
            self.felt = [x for x in self.felt if x[0] > t - 100.0]
            for unit in places:
                last = live.field.units[unit].last_spike_ms
                if last is not None and last >= t:
                    self.felt.append((last, unit))
            rested = self.last_birth is None or t - self.last_birth >= self.rule.wait_ms
            if self.birth == "surprise" and touch["surprise"] > self.rule.line and rested:
                self._bear(t, places)

    def _surprise(self, t: float, places: list[int]) -> float:
        """Share of the places no Spark announced. Sparks that were right are kept."""
        said: set[int] = set()
        for s in self.sparks:
            if not s.fired or s.fired[-1] <= t - 60.0:
                continue
            if not any(abs(at + s.lag - t) <= 8.0 for at in s.fired):
                continue
            least = self.rule.known * self.rule.push
            right = [
                u for u, w in zip(s.target, s.weight, strict=True) if u in places and w >= least
            ]
            said.update(right)
            if 2 * len(right) > len(s.target):
                self._was_right(s, right)
        return 1.0 - len(said) / len(places)

    def _was_right(self, s: Spark, places: Sequence[int]) -> None:
        for i, unit in enumerate(s.target):
            if unit in places:
                s.weight[i] = self.rule.push
                s.use[i] += 1.0

    def _bear(self, t: float, places: list[int]) -> None:
        r = self.rule
        early = {u: at for at, u in self.felt if t - 40.0 <= at <= t - 8.0}
        if len(early) < 2:  # one place and what follows cannot be told from noise
            return
        same = [s for s in self.sparks if _same(s.source, early) and _same(s.target, places)]
        for s in same:  # it was there and did not fire this time
            self._was_right(s, places)
        if same or len(self.sparks) >= r.room:
            return
        last = max(early.values())
        self.born += 1
        self.last_birth = t + 2.0
        self.sparks.append(
            Spark(
                number=self.born,
                born_ms=t + 2.0,
                source=list(early),
                target=list(places),
                # they arrive together 3 ms after the last one; what the Spark then says
                # arrives as late as the touch did (22 ms: the field's longest delays)
                delay=[3.0 + last - at for at in early.values()],
                lag=min(max(t - (last + 4.0), 2.5), 22.0),
                weight=[r.push] * len(places),
                use=[0.0] * len(places),
                updated_ms=t + 2.0,
            )
        )
        self._index()

    # -- snapshots ---------------------------------------------------------

    def state_dict(self) -> dict[str, Any]:
        return {
            "rule": asdict(self.rule),
            "birth": self.birth,
            "sparks": [asdict(s) for s in self.sparks],
            "born": self.born,
            "touches": [dict(x, places=list(x["places"])) for x in self.touches],
            "felt": [list(x) for x in self.felt],
            "last_birth": self.last_birth,
            "since_ms": self.since_ms,
            "inputs": self.inputs,
            "settings_log": [dict(row) for row in self.settings_log],
            "planned": [dict(row) for row in self._planned],
        }

    def load_state_dict(self, live: LiveField, value: dict[str, Any]) -> None:
        self._live = None  # restoring is not a switch
        self.rule = BirthRule(**value["rule"])
        self.birth = value["birth"]
        self.sparks = [
            Spark(**{k: list(v) if isinstance(v, list) else v for k, v in row.items()})
            for row in value["sparks"]
        ]
        for s in self.sparks:
            s.coming = [list(x) for x in s.coming]
        self.born = int(value["born"])
        self.fired = []
        self.touches = deque(dict(x, places=list(x["places"])) for x in value["touches"])
        self.felt = [(float(t), int(u)) for t, u in value["felt"]]
        self.last_birth = value["last_birth"]
        self.since_ms = float(value["since_ms"])
        self.inputs = int(value["inputs"])
        self.settings_log = [dict(row) for row in value["settings_log"]]
        self._planned = [dict(row) for row in value["planned"]]
        self._index()
        self._live = live


def _same(its: Sequence[int], now: Iterable[int]) -> bool:
    """All of the shorter list is in the other: a place that failed to fire is no news."""
    now = set(now)
    return len(now.intersection(its)) == min(len(its), len(now))
