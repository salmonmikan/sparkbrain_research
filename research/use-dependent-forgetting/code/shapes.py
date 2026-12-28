"""Fields of another size or density than the runtime's 16 x 8 one.

The wiring generator is the runtime's (``grid_topology``); only what it is asked for changes.
``radius`` is how far a unit's local connections reach (1.5: the 8 around it), ``far`` how many
long ones it draws. ``matched``: every weight is multiplied by one number per shape so that a
unit's excitatory input total is, on average over ``MATCH_WIRINGS``, what it is in the runtime's
field. Without it, more connections also means more input.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from functools import cache
from typing import Any

from sparkbrain.runtime import FieldPhysics
from sparkbrain.runtime.live import build_field
from sparkbrain.v04.field import ExcitableFieldConfig, TemporalExcitableField
from sparkbrain.v04.topology import grid_topology

MATCH_WIRINGS = range(41, 49)


@dataclass(frozen=True)
class Shape:
    width: int = 16
    height: int = 8
    radius: float = 1.5
    far: int = 1
    matched: bool = True

    def physics(self, **changes: Any) -> FieldPhysics:
        return FieldPhysics(width=self.width, height=self.height, **changes)

    def place(self, name: str) -> tuple[int, ...]:
        """The receptors of a place: the same part of the row as 1-5 and 10-14 of 16."""
        w = self.width
        left = tuple(x for x in range(w) if w <= 16 * (x + 0.5) <= 6 * w)
        return left if name == "left" else tuple(sorted(w - 1 - x for x in left))

    def build(self, physics: FieldPhysics, topology: int) -> TemporalExcitableField:
        fld = self._raw(physics, topology)
        if self.matched:
            for e in fld.connections.values():
                e.weight *= _match(self)
        return fld

    def _raw(self, physics: FieldPhysics, topology: int) -> TemporalExcitableField:
        config = ExcitableFieldConfig(
            adaptation_increment=physics.fatigue_increment,
            adaptation_tau_ms=physics.fatigue_tau_ms,
            max_events_per_run=5_000_000,
            max_spikes_per_run=5_000_000,
        )
        fld = TemporalExcitableField(
            grid_topology(width=self.width, height=self.height, receptor_rows=1, seed=topology,
                          local_radius=self.radius, long_range_edges_per_unit=self.far),
            config,
        )  # fmt: skip
        for e in fld.connections.values():
            if e.weight > 0:
                e.weight *= physics.exc_gain
        return fld


RUNTIME = Shape()


def input_total(fld: TemporalExcitableField) -> float:
    """Mean excitatory input total of a unit."""
    return sum(e.weight for e in fld.connections.values() if e.weight > 0) / len(fld.units)


@cache
def _match(shape: Shape) -> float:
    if replace(shape, matched=True) == RUNTIME:
        return 1.0
    p = FieldPhysics()
    here = sum(input_total(shape._raw(shape.physics(), t)) for t in MATCH_WIRINGS)
    return sum(input_total(build_field(p, topology_seed=t)) for t in MATCH_WIRINGS) / here
