"""The more a connection is used, the longer it stays; unused ones are forgotten.

A ``Mechanism`` for ``sparkbrain.runtime.LiveField``: it is meant to stay on for as long as
the field runs. The program fixes only *how* a connection grows and fades. Every
excitatory connection carries two numbers that change while the field runs:

  weight  how strongly it passes firing on (what the field itself feels)
  use     how often its two ends have fired together (its record of being used)

1. Use: when unit t spikes and an excitatory source s spiked in the last ``window_ms``
   (strictly before), the weight of s -> t grows by ``eta`` times its starting weight, up
   to ``cap`` times the starting weight, and its use goes up by 1. This is the co-firing
   rule of research/firing-and-wiring (spikes in time order, #228).
2. Budget: a unit's total incoming excitatory weight never exceeds its starting total.
   What is over the budget is taken from the unit's inputs; an input gives up a share
   proportional to weight / (1 + hold * use), so much-used inputs give up less.
3. Forgetting: every weight fades toward zero all the time, with time constant
   ``tau_ms * (1 + hold * use)``. ``use`` itself fades with ``use_tau_ms``.

4. Refill (off by default; ``refill_ms``, ``refill_hz``): a unit that fires less than
   ``refill_hz`` gets all its inputs multiplied by the same factor, step by step, until its
   total is back at its budget. What faded on unused inputs so returns to the inputs that
   are left, and the ratios between them do not change.

5. Rival (off by default; ``rival``): of two connections that join the same two units, one each
   way, the less used one grows and counts its use more slowly, in proportion to how far it is
   behind. So the way that was learned first is not joined by the way back.

``idle`` (default 1 = no difference) is for experiment arms only: growth and use count
``idle`` times as much while no input is arriving, i.e. later than ``input_tail_ms`` after
the last arrival. Learning still never stops; it is weaker while the field runs by itself.

``hold = 0`` switches the user's idea off (everything fades at the same speed and gives up
weight equally) and keeps the rest; ``tau_ms = inf`` switches fading off. With both, the
rule is the ``scaled`` co-firing rule except that the sum is a ceiling.

``gate`` "off" freezes both growth and fading; the experiments use it only in copies of the
field that are probed and thrown away.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np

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
    idle: float = 1.0
    input_tail_ms: float = 50.0
    # how much one co-firing counts as use while no input arrives (None: as much as ``idle``).
    # 0 = only what is used while an input arrives makes a connection hard to forget.
    idle_use: float | None = None
    # A unit firing less than ``refill_hz`` (its own rate over the last ~10 s) gets all its
    # inputs multiplied up toward its budget, with this time constant at rate 0 and slower the
    # nearer it is to ``refill_hz``. Ratios between its inputs stay. inf = off.
    refill_ms: float = math.inf
    refill_hz: float = 4.0
    # Where two units are connected both ways and t -> s has been used more than s -> t, growth
    # and use of s -> t count ((1 + its use) / (1 + use of t -> s)) ** rival times. 0 = off.
    rival: float = 0.0


class UsePlasticity:
    name = "use_dependent"

    def __init__(self, rule: UseRule | None = None) -> None:
        self.rule = rule or UseRule()
        self.gate = "on"  # "on" or "off": off freezes growth and fading (for read-outs)

    def attach(self, live: Any) -> None:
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
        self.rate = dict.fromkeys(fld.units, 0.0)  # spikes per second, leaky
        self.since_ms = 0.0
        self.busy_until = -1.0

    def _index(self, live: Any) -> None:
        self.incoming: dict[int, list[int]] = {u: [] for u in live.field.units}
        for i, (_, t) in enumerate(self.keys):
            self.incoming[t].append(i)
        at = {k: i for i, k in enumerate(self.keys)}
        self.back = [at.get((t, s)) for s, t in self.keys]  # the connection the other way
        self.budget = {}
        for u, rows in self.incoming.items():
            total = 0.0
            for i in rows:
                total += self.w0[i]
            self.budget[u] = total

    def on_input(self, live: Any, applied: Any) -> None:
        until = applied.t_ms + applied.stimulus.span_ms + 1.0 + self.rule.input_tail_ms
        self.busy_until = max(self.busy_until, until)

    def after_step(self, live: Any, spikes: Any) -> None:
        on = self.gate == "on"
        r = self.rule
        busy = live.t <= self.busy_until
        much = 1.0 if busy else r.idle
        used = 1.0 if busy else r.idle if r.idle_use is None else r.idle_use
        for t_ms, unit in sorted(spikes):
            if on:
                self._co_fire(t_ms, unit, much, used)
                self.rate[unit] += 1000.0 / RATE_TAU_MS
            self.last[unit] = t_ms
        if not on:
            return
        self.since_ms += 1.0
        if self.since_ms >= UPDATE_MS:
            self._fade(self.since_ms)
            self.since_ms = 0.0

    def _co_fire(self, t_ms: float, unit: int, much: float, used: float) -> None:
        r = self.rule
        rows = self.incoming[unit]
        changed = False
        for i in rows:
            e = self.edges[i]
            last = self.last[e.source_id]
            if last is None or not (t_ms - r.window_ms <= last < t_ms):
                continue
            w0, part, other = self.w0[i], 1.0, self.back[i]
            if r.rival > 0 and other is not None and self.use[other] > self.use[i]:
                part = ((1.0 + self.use[i]) / (1.0 + self.use[other])) ** r.rival
            e.weight = min(e.weight + much * part * r.eta * w0, max(r.cap * w0, e.weight))
            self.use[i] += used * part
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
        if math.isfinite(r.refill_ms):
            self._refill(1.0 - math.exp(-dt / r.refill_ms))
        keep = math.exp(-dt / RATE_TAU_MS)
        for u in self.rate:
            self.rate[u] *= keep

    def _refill(self, part: float) -> None:
        r = self.rule
        for u, rows in self.incoming.items():
            quiet = 1.0 - self.rate[u] / r.refill_hz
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

    # -- snapshots ---------------------------------------------------------

    def state_dict(self) -> dict[str, Any]:
        rule = {k: (None if v == math.inf else v) for k, v in asdict(self.rule).items()}
        rule["idle_use"] = self.rule.idle if self.rule.idle_use is None else self.rule.idle_use
        return {
            "rule": rule,
            "gate": self.gate,
            "keys": [list(k) for k in self.keys],
            "w0": self.w0,
            "use": self.use,
            "since_ms": self.since_ms,
            "busy_until": self.busy_until,
            "last": sorted([u, t] for u, t in self.last.items()),
            "rate": sorted([u, x] for u, x in self.rate.items()),
        }

    def load_state_dict(self, live: Any, value: dict[str, Any]) -> None:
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
        self.rate = {int(u): float(x) for u, x in value["rate"]}
