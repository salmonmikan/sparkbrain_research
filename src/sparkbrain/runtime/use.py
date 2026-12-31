"""Use-dependent plasticity: the more a connection is used, the longer it stays.

The rule of research/use-dependent-forgetting (#231), as a ``LiveField`` mechanism that can
stay on for as long as the field runs. The program fixes only *how* a connection grows and
fades. Every excitatory connection carries two numbers that change while the field runs:

  weight  how strongly it passes firing on (what the field itself feels)
  use     how often its two ends have fired together (its record of being used)

1. Use: when unit t spikes and an excitatory source s spiked in the last ``window_ms``
   (strictly before), the weight of s -> t grows by ``eta`` times its starting weight, up
   to ``cap`` times the starting weight, and its use goes up by 1.
2. Budget: a unit's total incoming excitatory weight never exceeds its starting total.
   What is over the budget is taken from the unit's inputs; an input gives up a share
   proportional to weight / (1 + hold * use), so much-used inputs give up less.
3. Forgetting: every weight fades toward zero all the time, with time constant
   ``tau_ms / forget * (1 + hold * use)``. ``use`` itself fades with ``use_tau_ms``.

``idle`` is how much of the learning is left while no input is arriving (later than
``input_tail_ms`` after the last arrival): growth and use count ``idle`` times as much.
Forgetting goes on at its own speed. 1 = learn the same all the time; 0.03 = weaker, but
never stopped. The default is 0.03: at 1 the field's own firing overwrites the trace of a
stroke within 30 s, at 0.03 the trace stays in the wiring (C004-C006 of the theme). The
price is that the field learns less from what it does by itself: left alone for minutes,
most connections fade and its own firing settles at about half (results/long_run of the
theme). ``mech.idle = 1.0`` switches it while the field runs.

``forget`` is the speed of forgetting: 1 = as in the experiments' default (``tau_ms``),
0.25 = 4 times slower, 0 = never. Slower forgetting keeps the field firing and the trace of
an often repeated stroke in the wiring (0.25 with idle 0.03: C019, C020 of the theme), but
connections of a rarely touched place then stay as strong as those of an often touched one
(C024). ``mech.forget = 0.25`` switches it while the field runs. Fading is applied every
50 ms, so a new speed counts from the next of these steps. Slowing it down does not bring
back what is already forgotten: a field that has thinned out stays quiet (observed for 90 s).

``count`` says which firing together goes into ``use``, the record that makes a connection
hard to forget. "all" (default): all of it, as described above. "input": only what happens
while input is arriving; what the field does by itself still makes weights grow (``idle``
times as much) but earns no staying power. This keeps connections of an often touched place
stronger than those of a rarely touched one, also minutes later (C030, C035 of the theme),
but not on its own: with the other settings at their defaults the field's own firing drops
to about 40 % of a field that does not learn (C029). The experiments paired it with
``idle=0.01, forget=0.25`` (about 80 %). ``mech.count = "input"`` switches it while the
field runs; use earned before the switch is kept.

``refill`` keeps the field firing while unused connections fade: a unit that fires less often
than this many times a second (its own rate over the last ~10 s) gets all the inputs it has
left multiplied by the same factor, step by step, until their total is back at its starting
total. The ratios between its inputs do not change, so an often touched place stays ahead.
0 (default) = off, 4 = as in the experiments, where ``count="input", idle=0.01, forget=0.5,
refill=4`` kept both the gap between an often and a rarely touched place and about 90 % of
the firing of a field that does not learn, in 16 of 16 wirings (C049-C052). 4 was fitted to
this field's own rate (about 5 spikes a second per unit); a field of another size or gain may
need another number. A connection that has faded to exactly nothing does not come back.
``mech.refill = 4`` switches it while the field runs.

``RECOMMENDED`` is that set of four. ``python -m sparkbrain.runtime --learn use`` starts with
it (not together with ``--birth surprise``, which was only tested without it); ``UseRule()``
itself keeps the defaults named above. In fields of 16x16 and 32x16 units and in a sparse one
the gap between places is smaller with it (C061-C064).

``own`` lets what the field does by itself make connections last a little: while no input is
arriving, firing together counts this much as use, but only against fading. When a unit's
inputs have to give way to a growing one (2. above) it does not count, so what the field keeps
alive by itself does not block what comes in anew. 0 (default) = off, 0.1 = as in
research/replay-consolidation (experiment 4). It comes on top of ``idle`` and ``count``.
``mech.own = 0.1`` switches it while the field runs; what was earned before is kept.

``grow`` lets connections appear that were not there at the start (research/assembly-chain,
experiment 8). For every excitatory unit s and every unit t it does not reach, a count goes up
by 1 when t fires within ``grow_reach_ms`` after s and down by 1 when s fires after t (``idle``
times as much without input), and fades with ``tau_ms / forget``. At ``grow_need`` the
connection s -> t appears, with the weight and delay of a long-range one. From then on it is
used, gives way and fades like the others, except that "just before" means ``grow_reach_ms``
for it. The unit's budget stays what it was, so new connections share it with the old ones.
``grow`` is how many a unit can get in its whole life: 0 (default) = off, 8 = as in the
experiments. A faded one leaves no room for another, so growth ends once every unit that has
partners has had its share. ``mech.grow = 8`` switches it while the field runs. Switched off,
the counts are gone and no more appear, but those that did stay.

Every change of a setting is kept in ``settings_log`` with its field time and the number of
inputs that had come by then (which of the two came first at the same time can matter).
Together with the field's ``input_log`` it rebuilds a run in which settings were switched:
``replay(..., mechanisms=[UsePlasticity.from_settings(log)])``.

``gate`` "off" freezes growth and forgetting (spike times are still tracked).

With the same settings the weights change exactly as with the theme's ``code/rule.py``
(src/sparkbrain/runtime/tests/). Nothing uses this rule unless it is attached.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import asdict, dataclass, replace
from typing import Any

import numpy as np

from sparkbrain.v04.topology import Connection

from .live import AppliedInput, LiveField, Spikes

UPDATE_MS = 50.0  # fading is applied in steps of this length
RATE_TAU_MS = 10_000.0  # a unit's own rate is counted over about this long


@dataclass(frozen=True)
class UseRule:
    eta: float = 0.10
    window_ms: float = 20.0
    cap: float = 3.0
    tau_ms: float = 5000.0
    hold: float = 1.0
    use_tau_ms: float = math.inf
    idle: float = 0.03
    input_tail_ms: float = 50.0
    forget: float = 1.0
    count: str = "all"
    refill: float = 0.0  # spikes per second below which a unit is refilled; 0 = off
    refill_ms: float = 1000.0  # time constant of refilling at rate 0; slower nearer ``refill``
    own: float = 0.0  # use per firing together without input, against fading only; 0 = off
    grow: int = 0  # connections that can appear at a unit; 0 = off
    grow_reach_ms: float = 60.0
    grow_need: float = 10.0
    grow_weight: float = 0.65 * 0.34  # a long-range connection's own, before the field's gain

    def __post_init__(self) -> None:
        if not 0.0 <= self.idle <= 1.0:
            raise ValueError("idle must be between 0 and 1")
        if not 0.0 <= self.forget < math.inf:
            raise ValueError("forget must be 0 or more (1 = default speed, 0.25 = 4x slower)")
        if self.count not in ("all", "input"):
            raise ValueError("count must be 'all' or 'input'")
        if not 0.0 <= self.refill < math.inf:
            raise ValueError("refill must be 0 (off) or more, in spikes per second (4 = tested)")
        if not self.refill_ms > 0.0:
            raise ValueError("refill_ms must be more than 0")
        if not 0.0 <= self.own <= 1.0:
            raise ValueError("own must be between 0 (off) and 1 (0.1 = tested)")
        if not (self.grow >= 0 and float(self.grow).is_integer()):
            raise ValueError("grow must be a whole number, 0 (off) or more (8 = tested)")
        if not (self.grow_reach_ms > 0 and self.grow_need > 0 and self.grow_weight > 0):
            raise ValueError("grow_reach_ms, grow_need and grow_weight must be more than 0")


# keeps both the gap between places and the firing (C049-C052, C057); use it from the start
RECOMMENDED = UseRule(idle=0.01, forget=0.5, count="input", refill=4.0)


def _to_json(settings: dict[str, Any]) -> dict[str, Any]:
    return {k: (None if v == math.inf else v) for k, v in settings.items()}


def _from_json(settings: dict[str, Any]) -> dict[str, Any]:
    return {k: (math.inf if v is None else v) for k, v in settings.items()}


def _settings(row: dict[str, Any]) -> dict[str, Any]:
    """A row of the settings log without the moment it belongs to."""
    return _from_json({k: v for k, v in row.items() if k not in ("t_ms", "inputs")})


class UsePlasticity:
    name = "use_dependent"

    def __init__(self, rule: UseRule | None = None, *, gate: str = "on") -> None:
        self._live: LiveField | None = None
        self.settings_log: list[dict[str, Any]] = []  # the first row holds every setting
        self._planned: list[dict[str, Any]] = []  # changes a replay still has to make
        self.inputs = 0  # inputs seen so far
        self._rule = rule or UseRule()
        self.gate = gate

    @classmethod
    def from_settings(cls, log: Iterable[dict[str, Any]]) -> UsePlasticity:
        """A mechanism that starts with the first row of a ``settings_log`` and makes the
        later changes at the same field times. For ``replay``."""
        rows = [dict(row) for row in log]
        if not rows or rows[0]["t_ms"] != 0.0:
            raise ValueError("the settings log must start at field time 0")
        first = _settings(rows[0])
        gate = first.pop("gate")
        mech = cls(UseRule(**first), gate=gate)
        mech._planned = rows[1:]
        return mech

    @property
    def rule(self) -> UseRule:
        return self._rule

    @rule.setter
    def rule(self, value: UseRule) -> None:
        old = asdict(self._rule)
        self._rule = value
        if self._live is not None and bool(value.grow) != bool(old["grow"]):
            self.counts = np.zeros_like(self.counts)
        self._note({k: v for k, v in asdict(value).items() if v != old[k]})

    def _note(self, changed: dict[str, Any]) -> None:
        if self._live is not None and changed:
            when = {"t_ms": self._live.t, "inputs": self.inputs}
            self.settings_log.append(when | _to_json(changed))

    def _start_log(self, live: LiveField) -> None:
        self._live = live
        start = {"gate": self.gate, **asdict(self._rule)}
        self.settings_log = [{"t_ms": live.t, "inputs": self.inputs} | _to_json(start)]

    def _make_planned_changes(self, live: LiveField) -> None:
        while self._planned:
            t, inputs = self._planned[0]["t_ms"], self._planned[0]["inputs"]
            if t > live.t or (t == live.t and inputs > self.inputs):
                return  # not yet, or an input of the same moment came first
            row = _settings(self._planned.pop(0))
            if "gate" in row:
                self.gate = row.pop("gate")
            if row:
                self.rule = replace(self.rule, **row)

    @property
    def gate(self) -> str:
        return self._gate

    @gate.setter
    def gate(self, value: str) -> None:
        if value not in ("on", "off"):
            raise ValueError("gate must be 'on' or 'off'")
        changed = value != getattr(self, "_gate", value)
        self._gate = value
        if changed:
            self._note({"gate": value})

    @property
    def idle(self) -> float:
        """Share of the learning left while no input is arriving; can be set while running."""
        return self.rule.idle

    @idle.setter
    def idle(self, value: float) -> None:
        self.rule = replace(self.rule, idle=float(value))

    @property
    def forget(self) -> float:
        """Speed of forgetting (1 = default, 0 = never); can be set while running."""
        return self.rule.forget

    @forget.setter
    def forget(self, value: float) -> None:
        self.rule = replace(self.rule, forget=float(value))

    @property
    def count(self) -> str:
        """Which use makes a connection last: "all", or only that during "input"; can be
        set while running."""
        return self.rule.count

    @count.setter
    def count(self, value: str) -> None:
        self.rule = replace(self.rule, count=value)

    @property
    def refill(self) -> float:
        """Units firing less often than this per second get their inputs back up toward their
        starting total (0 = off); can be set while running."""
        return self.rule.refill

    @refill.setter
    def refill(self, value: float) -> None:
        self.rule = replace(self.rule, refill=float(value))

    @property
    def own(self) -> float:
        """How much firing together without input counts as use, against fading only (0 = off);
        can be set while running."""
        return self.rule.own

    @own.setter
    def own(self, value: float) -> None:
        self.rule = replace(self.rule, own=float(value))

    @property
    def grow(self) -> int:
        """How many new connections can appear at a unit (0 = off); can be set while running."""
        return self.rule.grow

    @grow.setter
    def grow(self, value: int) -> None:
        number = float(value)
        self.rule = replace(self.rule, grow=int(number) if number.is_integer() else number)

    # -- Mechanism ---------------------------------------------------------

    def attach(self, live: LiveField) -> None:
        fld = live.field
        exc = sorted(
            k
            for k, e in fld.connections.items()
            if fld.units[e.source_id].excitatory and e.weight > 0
        )
        self.keys = exc
        self.edges = [fld.connections[k] for k in exc]
        self.w0 = [e.weight for e in self.edges]
        self.use = [0.0] * len(exc)
        self.own_use = [0.0] * len(exc)  # what ``own`` has counted
        self.at_start = len(exc)  # the connections after these have grown
        self.last: dict[int, float | None] = {u: st.last_spike_ms for u, st in fld.units.items()}
        self._index(live)
        self.rate = dict.fromkeys(fld.units, 0.0)  # spikes per second, leaky
        self.rate_ms = 0.0
        self.since_ms = 0.0
        self.busy_until = -1.0
        self.inputs = 0
        self._start_log(live)
        self._make_planned_changes(live)

    def _index(self, live: LiveField) -> None:
        self.incoming: dict[int, list[int]] = {u: [] for u in live.field.units}
        for i, (_, t) in enumerate(self.keys):
            self.incoming[t].append(i)
        self.budget = {}
        for u, rows in self.incoming.items():
            total = 0.0
            for i in rows:
                if i < self.at_start:
                    total += self.w0[i]
            self.budget[u] = total
            self._in_order(u)
        self.ids = sorted(live.field.units)
        self.at = {u: i for i, u in enumerate(self.ids)}
        # counts[s, t]: how much more often t fires after s than before it
        self.counts = np.zeros((len(self.ids), len(self.ids)))
        self.free = np.zeros(self.counts.shape, dtype=bool)  # where one could still appear
        for u, state in live.field.units.items():
            self.free[self.at[u]] = state.excitatory
        np.fill_diagonal(self.free, False)
        for s, t in live.field.connections:
            self.free[self.at[s], self.at[t]] = False
        self.when = np.array([math.nan if (t := self.last[u]) is None else t for u in self.ids])

    def _in_order(self, unit: int) -> None:
        """The grown inputs of a unit come after the others, by source: sums stay the same
        after a snapshot, whichever appeared first."""
        self.incoming[unit].sort(key=lambda i: (i >= self.at_start, self.keys[i][0]))

    def on_input(self, live: LiveField, applied: AppliedInput) -> None:
        until = applied.t_ms + applied.stimulus.span_ms + 1.0 + self.rule.input_tail_ms
        self.busy_until = max(self.busy_until, until)
        self.inputs += 1
        self._make_planned_changes(live)

    def after_step(self, live: LiveField, spikes: Spikes) -> None:
        on = self.gate == "on"
        busy = live.t <= self.busy_until
        much = 1.0 if busy else self.rule.idle
        used = much if busy or self.rule.count == "all" else 0.0
        own = 0.0 if busy else self.rule.own
        for t_ms, unit in sorted(spikes):
            if on:
                self._co_fire(t_ms, unit, much, used, own)
                if self.rule.grow and much > 0.0:
                    self._sprout(live, t_ms, unit, much)
            self.rate[unit] += 1000.0 / RATE_TAU_MS
            self.last[unit] = t_ms
            self.when[self.at[unit]] = t_ms
        if on:
            self.since_ms += 1.0
            if self.since_ms >= UPDATE_MS:
                self._fade(self.since_ms)
                self.since_ms = 0.0
        self.rate_ms += 1.0  # kept in every setting, so that ``refill`` can start at any time
        if self.rate_ms >= UPDATE_MS:
            keep = math.exp(-self.rate_ms / RATE_TAU_MS)
            for u in self.rate:
                self.rate[u] *= keep
            self.rate_ms = 0.0
        if self._planned:
            self._make_planned_changes(live)

    def _co_fire(self, t_ms: float, unit: int, much: float, used: float, own: float) -> None:
        r = self.rule
        rows = self.incoming[unit]
        changed = False
        for i in rows:
            e = self.edges[i]
            last = self.last[e.source_id]
            window = r.window_ms if i < self.at_start else r.grow_reach_ms
            if last is None or not (t_ms - window <= last < t_ms):
                continue
            w0 = self.w0[i]
            e.weight = min(e.weight + much * r.eta * w0, max(r.cap * w0, e.weight))
            self.use[i] += used
            self.own_use[i] += own
            changed = True
        if changed:
            self._keep_budget(rows, self.budget[unit])

    def _sprout(self, live: LiveField, t_ms: float, unit: int, much: float) -> None:
        r = self.rule
        u = self.at[unit]
        near = (t_ms - r.grow_reach_ms <= self.when) & (self.when < t_ms)
        near[u] = False
        self.counts[u, near] -= much
        self.counts[near, u] += much
        ready = near & self.free[:, u] & (self.counts[:, u] >= r.grow_need)
        for s in np.flatnonzero(ready):
            if sum(i >= self.at_start for i in self.incoming[unit]) >= r.grow:
                return
            self._appear(live, self.ids[s], unit)

    def _appear(self, live: LiveField, source: int, target: int) -> None:
        fld = live.field
        a, b = fld.units[source], fld.units[target]
        weight = self.rule.grow_weight * live.physics.exc_gain
        delay = 1.0 + 1.4 * math.hypot(a.x - b.x, a.y - b.y)  # as in v04/topology.py
        edge = Connection(source, target, weight, delay)
        fld.connections[source, target] = edge
        fld.incoming[target].append(edge)
        fld.outgoing[source].append(edge)
        fld.outgoing[source].sort(key=lambda e: (e.delay_ms, e.target_id))
        self.free[self.at[source], self.at[target]] = False
        self.incoming[target].append(len(self.keys))
        self.keys.append((source, target))
        self.edges.append(edge)
        self.w0.append(weight)
        self.use.append(0.0)
        self.own_use.append(0.0)
        self._in_order(target)

    def _keep_budget(self, rows: list[int], budget: float) -> None:
        total = 0.0
        for i in rows:
            total += self.edges[i].weight
        over = total - budget
        for _ in range(len(rows)):
            if over <= 1e-12:
                return
            share = 0.0
            for i in rows:
                share += self.edges[i].weight / (1.0 + self.rule.hold * self.use[i])
            if share <= 0.0:
                return
            left = over
            for i in rows:
                e = self.edges[i]
                part = e.weight / (1.0 + self.rule.hold * self.use[i])
                give = min(e.weight, over * part / share)
                e.weight -= give
                left -= give
            over = left  # more than 0 only when an input ran out and hit zero

    def _fade(self, dt: float) -> None:
        r = self.rule
        tau = r.tau_ms / r.forget if r.forget > 0 else math.inf
        if math.isfinite(tau):
            for i, e in enumerate(self.edges):
                use = self.use[i] + self.own_use[i]
                e.weight *= math.exp(-dt / (tau * (1.0 + r.hold * use)))
            if r.grow:
                self.counts *= math.exp(-dt / tau)
        if math.isfinite(r.use_tau_ms):
            keep = math.exp(-dt / r.use_tau_ms)
            self.use = [u * keep for u in self.use]
            self.own_use = [u * keep for u in self.own_use]
        if r.refill > 0:
            self._refill(1.0 - math.exp(-dt / r.refill_ms))

    def _refill(self, part: float) -> None:
        r = self.rule
        for u, rows in self.incoming.items():
            quiet = 1.0 - self.rate[u] / r.refill
            total = 0.0
            for i in rows:
                total += self.edges[i].weight
            if quiet <= 0.0 or total <= 0.0 or total >= self.budget[u]:
                continue
            by = 1.0 + (self.budget[u] - total) * part * quiet / total
            for i in rows:
                e = self.edges[i]
                e.weight = min(e.weight * by, max(r.cap * self.w0[i], e.weight))

    # -- reading -----------------------------------------------------------

    def weights(self) -> np.ndarray:
        return np.array([e.weight for e in self.edges])

    def grown(self) -> list[tuple[int, int]]:
        """(source, target) of every connection that was not there at the start."""
        return self.keys[self.at_start :]

    # -- snapshots ---------------------------------------------------------

    def state_dict(self) -> dict[str, Any]:
        return {
            "rule": _to_json(asdict(self.rule)),
            "gate": self.gate,
            "keys": [list(k) for k in self.keys],
            "w0": list(self.w0),
            "use": list(self.use),
            "own_use": list(self.own_use),
            "at_start": self.at_start,
            "counts": self._counts() if self.rule.grow else [],
            "since_ms": self.since_ms,
            "inputs": self.inputs,
            "busy_until": self.busy_until,
            "last": sorted([u, t] for u, t in self.last.items()),
            "rate": sorted([u, x] for u, x in self.rate.items()),
            "rate_ms": self.rate_ms,
            "settings_log": [dict(row) for row in self.settings_log],
            "planned": [dict(row) for row in self._planned],
        }

    def _counts(self) -> list[list[Any]]:
        """[source, target, count] of every pair that could still be connected."""
        ends = np.argwhere(self.free & (self.counts != 0.0))
        return [[self.ids[s], self.ids[t], float(self.counts[s, t])] for s, t in ends]

    def load_state_dict(self, live: LiveField, value: dict[str, Any]) -> None:
        self._live = None  # restoring is not a change of settings
        self._rule = UseRule(**_from_json(value["rule"]))
        # not attach(): a fully faded connection has weight 0 and would be missed
        self.keys = [(int(s), int(t)) for s, t in value["keys"]]
        self.edges = [live.field.connections[k] for k in self.keys]
        self.gate = value["gate"]
        self.w0 = [float(w) for w in value["w0"]]
        self.use = [float(u) for u in value["use"]]
        # snapshots from before ``own`` and ``grow``: nothing counted, nothing grown
        self.own_use = [float(u) for u in value.get("own_use", [0.0] * len(self.use))]
        self.at_start = int(value.get("at_start", len(self.keys)))
        self.last = {int(u): (None if t is None else float(t)) for u, t in value["last"]}
        self._index(live)
        for s, t, much in value.get("counts", []):
            self.counts[self.at[int(s)], self.at[int(t)]] = float(much)
        self.since_ms = float(value["since_ms"])
        self.inputs = int(value.get("inputs", 0))
        self.busy_until = float(value["busy_until"])
        # snapshots from before the rate was kept: every unit starts at the field's average
        average = live.total_spikes / len(live.field.units) / max(live.t / 1000.0, 1.0)
        rates = value.get("rate", [[u, average] for u in live.field.units])
        self.rate = {int(u): float(x) for u, x in rates}
        self.rate_ms = float(value.get("rate_ms", 0.0))
        self._start_log(live)  # snapshots from before the log: known only from here on
        if "settings_log" in value:
            self.settings_log = [dict(row) for row in value["settings_log"]]
        self._planned = [dict(row) for row in value.get("planned", [])]
