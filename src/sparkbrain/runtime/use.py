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
   ``tau_ms * (1 + hold * use)``. ``use`` itself fades with ``use_tau_ms``.

``idle`` is how much of the learning is left while no input is arriving (later than
``input_tail_ms`` after the last arrival): growth and use count ``idle`` times as much.
Forgetting goes on at its own speed. 1 = learn the same all the time; 0.03 = weaker, but
never stopped. The default is 0.03: at 1 the field's own firing overwrites the trace of a
stroke within 30 s, at 0.03 the trace stays in the wiring (C004-C006 of the theme). The
price is that the field learns less from what it does by itself: left alone for minutes,
most connections fade and its own firing settles at about half (results/long_run of the
theme). ``mech.idle = 1.0`` switches it while the field runs.

``gate`` "off" freezes growth and forgetting (spike times are still tracked).

With the same settings the weights change exactly as with the theme's ``code/rule.py``
(src/sparkbrain/runtime/tests/). Nothing uses this rule unless it is attached.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, replace
from typing import Any

import numpy as np

from .live import AppliedInput, LiveField, Spikes

UPDATE_MS = 50.0  # fading is applied in steps of this length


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

    def __post_init__(self) -> None:
        if not 0.0 <= self.idle <= 1.0:
            raise ValueError("idle must be between 0 and 1")


class UsePlasticity:
    name = "use_dependent"

    def __init__(self, rule: UseRule | None = None, *, gate: str = "on") -> None:
        self.rule = rule or UseRule()
        self.gate = gate

    @property
    def gate(self) -> str:
        return self._gate

    @gate.setter
    def gate(self, value: str) -> None:
        if value not in ("on", "off"):
            raise ValueError("gate must be 'on' or 'off'")
        self._gate = value

    @property
    def idle(self) -> float:
        """Share of the learning left while no input is arriving; can be set while running."""
        return self.rule.idle

    @idle.setter
    def idle(self, value: float) -> None:
        self.rule = replace(self.rule, idle=float(value))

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
        self._index(live)
        self.last: dict[int, float | None] = {u: st.last_spike_ms for u, st in fld.units.items()}
        self.since_ms = 0.0
        self.busy_until = -1.0

    def _index(self, live: LiveField) -> None:
        self.incoming: dict[int, list[int]] = {u: [] for u in live.field.units}
        for i, (_, t) in enumerate(self.keys):
            self.incoming[t].append(i)
        self.budget = {}
        for u, rows in self.incoming.items():
            total = 0.0
            for i in rows:
                total += self.w0[i]
            self.budget[u] = total

    def on_input(self, live: LiveField, applied: AppliedInput) -> None:
        until = applied.t_ms + applied.stimulus.span_ms + 1.0 + self.rule.input_tail_ms
        self.busy_until = max(self.busy_until, until)

    def after_step(self, live: LiveField, spikes: Spikes) -> None:
        on = self.gate == "on"
        much = 1.0 if live.t <= self.busy_until else self.rule.idle
        for t_ms, unit in sorted(spikes):
            if on:
                self._co_fire(t_ms, unit, much)
            self.last[unit] = t_ms
        if not on:
            return
        self.since_ms += 1.0
        if self.since_ms >= UPDATE_MS:
            self._fade(self.since_ms)
            self.since_ms = 0.0

    def _co_fire(self, t_ms: float, unit: int, much: float) -> None:
        r = self.rule
        rows = self.incoming[unit]
        changed = False
        for i in rows:
            e = self.edges[i]
            last = self.last[e.source_id]
            if last is None or not (t_ms - r.window_ms <= last < t_ms):
                continue
            w0 = self.w0[i]
            e.weight = min(e.weight + much * r.eta * w0, max(r.cap * w0, e.weight))
            self.use[i] += much
            changed = True
        if changed:
            self._keep_budget(rows, self.budget[unit])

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
        if math.isfinite(r.tau_ms):
            for i, e in enumerate(self.edges):
                e.weight *= math.exp(-dt / (r.tau_ms * (1.0 + r.hold * self.use[i])))
        if math.isfinite(r.use_tau_ms):
            keep = math.exp(-dt / r.use_tau_ms)
            self.use = [u * keep for u in self.use]

    # -- reading -----------------------------------------------------------

    def weights(self) -> np.ndarray:
        return np.array([e.weight for e in self.edges])

    # -- snapshots ---------------------------------------------------------

    def state_dict(self) -> dict[str, Any]:
        rule = {k: (None if v == math.inf else v) for k, v in asdict(self.rule).items()}
        return {
            "rule": rule,
            "gate": self.gate,
            "keys": [list(k) for k in self.keys],
            "w0": list(self.w0),
            "use": list(self.use),
            "since_ms": self.since_ms,
            "busy_until": self.busy_until,
            "last": sorted([u, t] for u, t in self.last.items()),
        }

    def load_state_dict(self, live: LiveField, value: dict[str, Any]) -> None:
        self.rule = UseRule(**{k: (math.inf if v is None else v) for k, v in value["rule"].items()})
        # not attach(): a fully faded connection has weight 0 and would be missed
        self.keys = [(int(s), int(t)) for s, t in value["keys"]]
        self.edges = [live.field.connections[k] for k in self.keys]
        self.gate = value["gate"]
        self.w0 = [float(w) for w in value["w0"]]
        self.use = [float(u) for u in value["use"]]
        self._index(live)
        self.since_ms = float(value["since_ms"])
        self.busy_until = float(value["busy_until"])
        self.last = {int(u): (None if t is None else float(t)) for u, t in value["last"]}
