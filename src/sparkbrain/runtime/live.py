"""A field that keeps running: one continuous timeline, input can cut in at any time.

Until now every experiment built a fresh field, gave it a fixed schedule and threw it
away (``scripts/exploratory_reverberation.py``, ``research/*/code``). ``LiveField``
keeps one field alive instead. Time only moves forward, whatever is still firing is
carried into what comes next, and a stimulus can be put in at whatever moment it
arrives.

The physics is the same as the reverberation experiments (#213, #217): the frozen v0.4
``TemporalExcitableField`` plus four mechanisms added from the outside: fatigue (the
field's own adaptation), global inhibition, small noise and slow self-regulation of each
unit's threshold. With the same physics and seed, ``LiveField`` produces exactly the same
spikes as ``exploratory_reverberation.Runner`` (src/sparkbrain/runtime/tests/), so results
measured either way can be compared.

``LiveField`` itself is single-threaded and deterministic: a run is fully defined by the
physics, the two seeds and the list of inputs with the time each was applied
(``input_log``). ``replay`` rebuilds a run from that list. ``sparkbrain.runtime.loop``
runs a ``LiveField`` in a background thread for the "keeps running" part.

Needs NumPy (the optional ``learned`` extra).
"""

from __future__ import annotations

import math
from collections import deque
from collections.abc import Callable, Iterable, Sequence
from dataclasses import asdict, dataclass, field
from typing import Any, Protocol

import numpy as np

from sparkbrain.v04.contracts import SynapticArrival
from sparkbrain.v04.field import ExcitableFieldConfig, TemporalExcitableField
from sparkbrain.v04.topology import grid_topology

SNAPSHOT_SCHEMA = "sparkbrain-live-field/1"
DT_MS = 1.0  # one step of the timeline

# (time offset from the moment the input is applied in ms, receptor index by x, current)
Schedule = Sequence[tuple[float, int, float]]
Spikes = tuple[tuple[float, int], ...]  # (time_ms, unit_id), in time order


@dataclass(frozen=True)
class FieldPhysics:
    """Shape of the field and the four mechanisms of the thinking spec (draft v0, sec. 4).

    The defaults are the edge band of research/reverberation (C001): excitatory gain 3.0
    with global inhibition 4, where a stroke keeps the field firing for a few hundred ms
    after the input ends without running away. Every other value is the same as
    ``exploratory_reverberation.Physics``.

    exc_gain             multiplies every excitatory connection weight
    fatigue_increment    threshold raise per spike (the field's adaptation)
    fatigue_tau_ms       how fast fatigue recovers
    inhibition           global inhibition: each ms, every unit gets
                         -inhibition * (spikes in the last ms) / units, 1 ms later
    noise_rate_hz        spontaneous kicks per unit per second
    noise_current        size of one kick
    homeo_eta            threshold change per (spikes/s above target) per update
    homeo_target_hz      firing rate each unit is pulled toward
    """

    width: int = 16
    height: int = 8
    exc_gain: float = 3.0
    fatigue_increment: float = 0.16
    fatigue_tau_ms: float = 90.0
    inhibition: float = 4.0
    noise_rate_hz: float = 2.0
    noise_current: float = 0.45
    homeo_eta: float = 0.0005
    homeo_target_hz: float = 5.0
    homeo_period_ms: float = 50.0
    homeo_min: float = 0.3
    homeo_max: float = 2.5

    @property
    def n_units(self) -> int:
        return self.width * self.height


def build_field(physics: FieldPhysics, *, topology_seed: int = 41) -> TemporalExcitableField:
    topology = grid_topology(
        width=physics.width, height=physics.height, receptor_rows=1, seed=topology_seed
    )
    config = ExcitableFieldConfig(
        adaptation_increment=physics.fatigue_increment,
        adaptation_tau_ms=physics.fatigue_tau_ms,
        max_events_per_run=5_000_000,
        max_spikes_per_run=5_000_000,
    )
    fld = TemporalExcitableField(topology, config)
    for edge in fld.connections.values():
        if edge.weight > 0:
            edge.weight *= physics.exc_gain
    return fld


# ---------------------------------------------------------------------------
# inputs


def stroke(
    direction: str, *, width: int = 16, step_ms: float = 6.0, current: float = 1.2
) -> list[tuple[float, int, float]]:
    """A touch stroke across the receptor row, one receptor every ``step_ms``."""
    if direction not in ("forward", "backward"):
        raise ValueError("direction must be 'forward' or 'backward'")
    order = range(width) if direction == "forward" else range(width - 1, -1, -1)
    return [(i * step_ms, r, current) for i, r in enumerate(order)]


def poke(receptors: Iterable[int], *, current: float = 1.2) -> list[tuple[float, int, float]]:
    """Several receptors at once (e.g. the center poke of research/firing-and-wiring)."""
    return [(0.0, int(r), current) for r in receptors]


@dataclass(frozen=True)
class Stimulus:
    """One input. ``schedule`` offsets are relative to the moment it is applied."""

    schedule: tuple[tuple[float, int, float], ...]
    label: str = ""

    @classmethod
    def of(cls, schedule: Schedule, label: str = "") -> Stimulus:
        rows = tuple((float(t), int(r), float(c)) for t, r, c in schedule)
        for t, _, c in rows:
            if not (math.isfinite(t) and math.isfinite(c)) or t < 0:
                raise ValueError("offsets must be finite and >= 0, currents finite")
        return cls(rows, label)

    @property
    def span_ms(self) -> float:
        return max((t for t, _, _ in self.schedule), default=0.0)


@dataclass(frozen=True)
class AppliedInput:
    """An entry of ``LiveField.input_log``: what was put in and at which field time."""

    t_ms: float
    stimulus: Stimulus


# ---------------------------------------------------------------------------
# plug-ins


class Mechanism(Protocol):
    """Something that acts on the field after each 1 ms step (e.g. plasticity).

    ``after_step`` gets the spikes of that step in time order. ``on_input`` is told of
    every input when it goes in, whether or not ``input_log`` is kept. A mechanism that
    keeps state must provide ``state_dict``/``load_state_dict`` so snapshots include it.
    """

    name: str

    def attach(self, live: LiveField) -> None: ...

    def on_input(self, live: LiveField, applied: AppliedInput) -> None: ...

    def after_step(self, live: LiveField, spikes: Spikes) -> None: ...

    def state_dict(self) -> dict[str, Any]: ...

    def load_state_dict(self, live: LiveField, value: dict[str, Any]) -> None: ...


Observer = Callable[[float, Spikes], None]


# ---------------------------------------------------------------------------
# the field that keeps running


@dataclass
class _Activity:
    """Bounded record of recent firing (a run can go on for hours)."""

    keep_ms: int
    per_ms: deque = field(default_factory=deque)  # (t_end_ms, spike count)
    spikes: deque = field(default_factory=deque)  # (time_ms, unit)

    def add(self, t_end: float, spikes: Spikes) -> None:
        self.per_ms.append((t_end, len(spikes)))
        self.spikes.extend(spikes)
        horizon = t_end - self.keep_ms
        while self.per_ms and self.per_ms[0][0] <= horizon:
            self.per_ms.popleft()
        while self.spikes and self.spikes[0][0] < horizon:
            self.spikes.popleft()


class LiveField:
    """One continuous timeline of the field with the four mechanisms on top.

    >>> live = LiveField()
    >>> live.run(500)                       # keeps firing on its own (noise)
    >>> live.inject(stroke("forward"))      # cut in now
    >>> live.run(300)                       # the stroke's echo is carried forward
    """

    def __init__(
        self,
        physics: FieldPhysics | None = None,
        *,
        noise_seed: int = 0,
        topology_seed: int = 41,
        keep_activity_ms: int = 10_000,
        mechanisms: Sequence[Mechanism] = (),
        record_inputs: bool = True,
    ) -> None:
        self.physics = physics or FieldPhysics()
        self.noise_seed = int(noise_seed)
        self.topology_seed = int(topology_seed)
        self.field = build_field(self.physics, topology_seed=self.topology_seed)
        self.noise_rng = np.random.default_rng(self.noise_seed)
        self.t = 0.0
        self.unit_ids = sorted(self.field.units)
        self.receptors = sorted(self.field.receptor_ids, key=lambda u: self.field.units[u].x)
        n = self.physics.n_units
        if len(self.unit_ids) != n:
            raise ValueError("topology does not match physics.width * physics.height")
        self.counts_since_homeo = np.zeros(n)
        self.since_homeo_ms = 0.0
        self._kick = 0
        self.total_spikes = 0
        self.record_inputs = record_inputs
        self.input_log: list[AppliedInput] = []
        self.activity = _Activity(keep_activity_ms)
        self.observers: list[Observer] = []
        self.before_input: list[Callable[[Stimulus], None]] = []  # called, field untouched yet
        self.mechanisms: list[Mechanism] = []
        for mech in mechanisms:
            self.add_mechanism(mech)

    # -- plug-ins ----------------------------------------------------------

    def add_mechanism(self, mech: Mechanism) -> None:
        if any(m.name == mech.name for m in self.mechanisms):
            raise ValueError(f"mechanism {mech.name!r} already attached")
        mech.attach(self)
        self.mechanisms.append(mech)

    def add_observer(self, fn: Observer) -> None:
        """``fn(t_end_ms, spikes)`` is called after every 1 ms step."""
        self.observers.append(fn)

    # -- input -------------------------------------------------------------

    def _arrival(self, time_ms: float, unit: int, current: float, tag: str) -> None:
        self._kick += 1
        self.field.schedule_arrival(
            SynapticArrival(
                time_ms=time_ms,
                target_id=unit,
                current=current,
                source_id=None,
                pulse_id=f"{tag}{self._kick}",
            )
        )

    def inject(self, stimulus: Stimulus | Schedule, label: str = "") -> AppliedInput:
        """Put an input into the field now (offsets are counted from the current time)."""
        stim = stimulus if isinstance(stimulus, Stimulus) else Stimulus.of(stimulus, label)
        for _, r, _ in stim.schedule:
            if not 0 <= r < len(self.receptors):
                raise ValueError(f"receptor index {r} out of range")
        for fn in self.before_input:
            fn(stim)
        for offset, receptor_index, current in stim.schedule:
            self._arrival(self.t + offset, self.receptors[receptor_index], current, "s")
        applied = AppliedInput(self.t, stim)
        if self.record_inputs:
            self.input_log.append(applied)
        for mech in self.mechanisms:
            mech.on_input(self, applied)
        return applied

    # -- time --------------------------------------------------------------

    def step(self) -> Spikes:
        """Advance 1 ms. Returns the spikes of that ms as (time_ms, unit_id)."""
        p = self.physics
        n = p.n_units
        noise_p = p.noise_rate_hz * DT_MS / 1000.0
        # small noise: independent of the field state, so two runs with the same seed get
        # the same kicks whatever the input was.
        kicks = np.nonzero(self.noise_rng.random(n) < noise_p)[0]
        jitter = self.noise_rng.random(len(kicks))
        for unit, frac in zip(kicks, jitter, strict=True):
            self._arrival(self.t + frac * DT_MS, int(unit), p.noise_current, "n")
        end = self.t + DT_MS
        raw = self.field.run_until(end)
        spikes: Spikes = tuple((s.time_ms, s.unit_id) for s in raw)
        for _, unit in spikes:
            self.counts_since_homeo[unit] += 1
        # global inhibition: proportional to population activity in the last ms,
        # delivered to every unit 1 ms later.
        if p.inhibition > 0 and spikes:
            current = -p.inhibition * len(spikes) / n
            for unit in self.unit_ids:
                self._arrival(end + 1.0, unit, current, "i")
        self.t = end
        # slow self-regulation of each unit's base threshold
        self.since_homeo_ms += DT_MS
        if p.homeo_eta > 0 and self.since_homeo_ms >= p.homeo_period_ms:
            rate_hz = self.counts_since_homeo / (self.since_homeo_ms / 1000.0)
            for unit in self.unit_ids:
                state = self.field.units[unit]
                state.base_threshold = float(
                    np.clip(
                        state.base_threshold + p.homeo_eta * (rate_hz[unit] - p.homeo_target_hz),
                        p.homeo_min,
                        p.homeo_max,
                    )
                )
            self.counts_since_homeo[:] = 0
            self.since_homeo_ms = 0.0
        self.total_spikes += len(spikes)
        for mech in self.mechanisms:
            mech.after_step(self, spikes)
        self.activity.add(self.t, spikes)
        for fn in self.observers:
            fn(self.t, spikes)
        return spikes

    def run(self, duration_ms: float, *, bin_ms: int = 10) -> np.ndarray:
        """Advance ``duration_ms``; return spike counts per ``bin_ms`` bin x unit."""
        n_steps = int(round(duration_ms / DT_MS))
        bins = np.zeros((int(math.ceil(n_steps * DT_MS / bin_ms)), self.physics.n_units))
        for i in range(n_steps):
            b = int(i * DT_MS // bin_ms)
            for _, unit in self.step():
                bins[b, unit] += 1
        return bins

    # -- reading -----------------------------------------------------------

    def population_rate_hz(self, window_ms: float = 100.0) -> float:
        """Mean firing rate per unit over the last ``window_ms`` (bounded by keep_activity)."""
        horizon = self.t - window_ms
        rows = [c for t_end, c in self.activity.per_ms if t_end > horizon]
        if not rows:
            return 0.0
        return sum(rows) / self.physics.n_units / (len(rows) * DT_MS / 1000.0)

    def recent_unit_counts(self, window_ms: float = 100.0) -> np.ndarray:
        counts = np.zeros(self.physics.n_units)
        horizon = self.t - window_ms
        for t_ms, unit in self.activity.spikes:
            if t_ms >= horizon:
                counts[unit] += 1
        return counts

    def pending_events(self) -> int:
        return len(self.field._queue)

    # -- snapshots ---------------------------------------------------------

    def state_dict(self) -> dict[str, Any]:
        """Everything needed to continue the run exactly where it is (JSON-safe)."""
        return {
            "schema": SNAPSHOT_SCHEMA,
            "physics": asdict(self.physics),
            "noise_seed": self.noise_seed,
            "topology_seed": self.topology_seed,
            "t_ms": self.t,
            "kick": self._kick,
            "total_spikes": self.total_spikes,
            "noise_rng": self.noise_rng.bit_generator.state,
            "counts_since_homeo": self.counts_since_homeo.tolist(),
            "since_homeo_ms": self.since_homeo_ms,
            "field": self.field.state_dict(),
            "mechanisms": {m.name: m.state_dict() for m in self.mechanisms},
            "input_log": [
                {"t_ms": a.t_ms, "label": a.stimulus.label, "schedule": a.stimulus.schedule}
                for a in self.input_log
            ],
        }

    @classmethod
    def from_state_dict(
        cls,
        value: dict[str, Any],
        *,
        mechanisms: Sequence[Mechanism] = (),
        keep_activity_ms: int = 10_000,
    ) -> LiveField:
        """Rebuild a run from ``state_dict``. Pass the same kinds of mechanisms again;
        their state is restored from the snapshot. Recent activity is not restored."""
        if value.get("schema") != SNAPSHOT_SCHEMA:
            raise ValueError("not a live-field snapshot")
        live = cls(
            FieldPhysics(**value["physics"]),
            noise_seed=value["noise_seed"],
            topology_seed=value["topology_seed"],
            keep_activity_ms=keep_activity_ms,
        )
        live.field = TemporalExcitableField.from_state_dict(value["field"])
        live.unit_ids = sorted(live.field.units)
        live.receptors = sorted(live.field.receptor_ids, key=lambda u: live.field.units[u].x)
        live.t = float(value["t_ms"])
        live._kick = int(value["kick"])
        live.total_spikes = int(value["total_spikes"])
        live.noise_rng.bit_generator.state = value["noise_rng"]
        live.counts_since_homeo = np.array(value["counts_since_homeo"], dtype=float)
        live.since_homeo_ms = float(value["since_homeo_ms"])
        live.input_log = [
            AppliedInput(float(row["t_ms"]), Stimulus.of(row["schedule"], row["label"]))
            for row in value["input_log"]
        ]
        saved = value.get("mechanisms", {})
        names = {m.name for m in mechanisms}
        if names != set(saved):
            raise ValueError(f"snapshot has mechanisms {sorted(saved)}, got {sorted(names)}")
        for mech in mechanisms:
            mech.load_state_dict(live, saved[mech.name])
            live.mechanisms.append(mech)
        return live


def replay(
    physics: FieldPhysics,
    inputs: Iterable[AppliedInput],
    until_ms: float,
    *,
    noise_seed: int = 0,
    topology_seed: int = 41,
    mechanisms: Sequence[Mechanism] = (),
) -> LiveField:
    """Rebuild a run from its input log: same physics, seeds and inputs at the same times.

    Inputs are applied at whole-ms step boundaries, as ``LiveField`` and the background
    loop do, so the replay matches the original run spike for spike."""
    live = LiveField(
        physics, noise_seed=noise_seed, topology_seed=topology_seed, mechanisms=mechanisms
    )
    for applied in sorted(inputs, key=lambda a: a.t_ms):
        if applied.t_ms < live.t:
            raise ValueError("inputs must not be earlier than the current time")
        while live.t < applied.t_ms:
            live.step()
        live.inject(applied.stimulus)
    while live.t < until_ms:
        live.step()
    return live


__all__ = [
    "DT_MS",
    "AppliedInput",
    "FieldPhysics",
    "LiveField",
    "Mechanism",
    "Stimulus",
    "build_field",
    "poke",
    "replay",
    "stroke",
]
