"""Co-firing plasticity as a ``LiveField`` mechanism ("long memory = wiring").

The rule is the one of research/firing-and-wiring (#227, fixed in #228): when unit t
spikes and an excitatory source s spiked in the last ``window_ms`` (strictly before), the
weight s -> t grows by ``eta`` times its starting weight, up to ``cap`` times the starting
weight. With ``scaled`` the unit's total incoming excitatory weight is kept at its start
value (no runaway in firing-and-wiring C005). Spikes are handled in time order within the
1 ms step, as in the #228 fix. With the same settings it changes the weights exactly as
``research/firing-and-wiring/code/run.py``'s ``Learner`` does (tests/test_live_runtime.py).

``gate`` says when the rule is on, so it can be changed while the field keeps running:

  "on"     always
  "off"    never (spike times are still tracked)
  "input"  only while an input is being given: from the moment an input is applied until
           its last scheduled arrival plus ``input_tail_ms``. This is the "learn only
           during the stimulus" idea of firing-and-wiring (C001 vs C007), not yet tested
           as a claim.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import numpy as np

from .live import LiveField, Spikes

GATES = ("on", "off", "input")


@dataclass(frozen=True)
class CoFiringRule:
    eta: float = 0.10
    window_ms: float = 20.0
    cap: float = 3.0
    scaled: bool = True


class CoFiringPlasticity:
    name = "co_firing"

    def __init__(
        self, rule: CoFiringRule | None = None, *, gate: str = "input", input_tail_ms: float = 0.0
    ) -> None:
        self.rule = rule or CoFiringRule()
        self.gate = gate
        self.input_tail_ms = float(input_tail_ms)
        self._open_until = -1.0
        self._inputs_seen = 0

    @property
    def gate(self) -> str:
        return self._gate

    @gate.setter
    def gate(self, value: str) -> None:
        if value not in GATES:
            raise ValueError(f"gate must be one of {GATES}")
        self._gate = value

    # -- Mechanism ---------------------------------------------------------

    def attach(self, live: LiveField) -> None:
        fld = live.field
        self.w0 = {k: e.weight for k, e in fld.connections.items()}
        self.exc = {
            k
            for k, e in fld.connections.items()
            if fld.units[e.source_id].excitatory and e.weight > 0
        }
        self._index(live)
        self.incoming_total0 = {u: sum(e.weight for e in es) for u, es in self.incoming_exc.items()}
        self.last: dict[int, float | None] = {u: st.last_spike_ms for u, st in fld.units.items()}
        self._inputs_seen = len(live.input_log)

    def _index(self, live: LiveField) -> None:
        fld = live.field
        self.incoming_exc = {
            u: [e for e in fld.incoming[u] if (e.source_id, e.target_id) in self.exc]
            for u in fld.units
        }

    def learning_now(self, live: LiveField) -> bool:
        if self._gate == "on":
            return True
        if self._gate == "off":
            return False
        return live.t <= self._open_until

    def after_step(self, live: LiveField, spikes: Spikes) -> None:
        # the step that just ran covers (t - 1 ms, t]; an input applied at its start opens
        # the gate for that step
        for applied in live.input_log[self._inputs_seen :]:
            self._open_until = max(
                self._open_until,
                applied.t_ms + applied.stimulus.span_ms + 1.0 + self.input_tail_ms,
            )
        self._inputs_seen = len(live.input_log)
        learn = self.learning_now(live)
        rule = self.rule
        for t_ms, unit in sorted(spikes):
            if not learn:
                self.last[unit] = t_ms
                continue
            changed = False
            for edge in self.incoming_exc[unit]:
                last = self.last[edge.source_id]
                if last is None or not (t_ms - rule.window_ms <= last < t_ms):
                    continue
                w0 = self.w0[(edge.source_id, edge.target_id)]
                edge.weight = min(edge.weight + rule.eta * w0, rule.cap * w0)
                changed = True
            if changed and rule.scaled:
                total = sum(e.weight for e in self.incoming_exc[unit])
                factor = self.incoming_total0[unit] / total
                for e in self.incoming_exc[unit]:
                    e.weight *= factor
            self.last[unit] = t_ms

    # -- reading -----------------------------------------------------------

    def delta_w(self, live: LiveField) -> np.ndarray:
        conns = live.field.connections
        return np.array([conns[k].weight - self.w0[k] for k in sorted(self.exc)])

    # -- snapshots ---------------------------------------------------------

    def state_dict(self) -> dict[str, Any]:
        return {
            "rule": asdict(self.rule),
            "gate": self._gate,
            "input_tail_ms": self.input_tail_ms,
            "open_until": self._open_until,
            "inputs_seen": self._inputs_seen,
            "w0": [[s, t, w] for (s, t), w in sorted(self.w0.items())],
            "exc": sorted([s, t] for s, t in self.exc),
            "incoming_total0": sorted([u, w] for u, w in self.incoming_total0.items()),
            "last": sorted([u, t] for u, t in self.last.items()),
        }

    def load_state_dict(self, live: LiveField, value: dict[str, Any]) -> None:
        self.rule = CoFiringRule(**value["rule"])
        self.gate = value["gate"]
        self.input_tail_ms = float(value["input_tail_ms"])
        self._open_until = float(value["open_until"])
        self._inputs_seen = int(value["inputs_seen"])
        self.w0 = {(int(s), int(t)): float(w) for s, t, w in value["w0"]}
        self.exc = {(int(s), int(t)) for s, t in value["exc"]}
        self.incoming_total0 = {int(u): float(w) for u, w in value["incoming_total0"]}
        self.last = {int(u): (None if t is None else float(t)) for u, t in value["last"]}
        self._index(live)
