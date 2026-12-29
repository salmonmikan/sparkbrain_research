"""Python side of fast.c: the runtime's field in C, spike-for-spike the same.

``FastLive`` starts from a fresh ``LiveField`` and one learning rule. The library is
compiled on first use into the system temp folder with ``cc`` (set ``CC`` to change it).
"""

from __future__ import annotations

import ctypes as ct
import hashlib
import math
import os
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
from rule import UsePlasticity
from shapes import Shape

from sparkbrain.runtime import CoFiringPlasticity, FieldPhysics, LiveField

SOURCE = Path(__file__).with_name("fast.c")
_lib: Any = None


def lib() -> Any:
    global _lib
    if _lib is None:
        tag = hashlib.sha256(SOURCE.read_bytes()).hexdigest()[:16]
        out = Path(tempfile.gettempdir()) / f"sparkbrain-use-{os.getuid()}-{tag}.so"
        if not out.exists():
            tmp = out.with_suffix(f".{os.getpid()}")
            cc = os.environ.get("CC", "cc")
            cmd = [cc, "-O2", "-ffp-contract=off", "-shared", "-fPIC", "-o", str(tmp)]
            subprocess.run([*cmd, str(SOURCE), "-lm"], check=True)
            tmp.replace(out)
        _lib = ct.CDLL(str(out))
        _lib.sim_new.restype = _lib.sim_clone.restype = ct.c_void_p
    return _lib


def _d(a: Any) -> Any:
    return np.ascontiguousarray(a, dtype=np.float64).ctypes.data_as(ct.c_void_p)


def _i(a: Any) -> Any:
    return np.ascontiguousarray(a, dtype=np.int32).ctypes.data_as(ct.c_void_p)


@lru_cache(maxsize=4)
def _drawn(noise_seed: int, n: int, prob: float, total_ms: int) -> tuple[list[int], Any, Any]:
    """The same kicks LiveField.step would draw."""
    rng = np.random.default_rng(noise_seed)
    ptr, units, times = [0], [], []
    for ms in range(total_ms):
        kicks = np.nonzero(rng.random(n) < prob)[0]
        for u, frac in zip(kicks, rng.random(len(kicks)), strict=True):
            units.append(int(u))
            times.append(ms + float(frac))
        ptr.append(len(units))
    return ptr, np.array(units, dtype=np.int32), np.array(times)


def draw_kicks(noise_seed: int, n: int, prob: float, total_ms: int) -> tuple[Any, Any, Any]:
    """Drawing takes longer than running the field, and lives of one seed share the draw:
    draw up to the next 20 s, remember it, and hand out the first ``total_ms``."""
    ptr, units, times = _drawn(noise_seed, n, prob, -(-total_ms // 20_000) * 20_000)
    last = ptr[total_ms]
    return ptr[: total_ms + 1], units[:last], times[:last]


def reshape(live: LiveField, shape: Shape) -> LiveField:
    """Give a fresh runtime field (no mechanisms yet) the wiring of another shape."""
    if (live.physics.width, live.physics.height) != (shape.width, shape.height) or live.mechanisms:
        raise ValueError("needs a fresh field of the shape's own size")
    live.field = shape.build(live.physics, live.topology_seed)
    live.receptors = sorted(live.field.receptor_ids, key=lambda u: live.field.units[u].x)
    return live


class FastLive:
    def __init__(
        self,
        physics: FieldPhysics,
        noise_seed: int,
        mech: Any,
        total_ms: int,
        topology_seed: int = 41,
        shape: Shape | None = None,
    ) -> None:
        live = LiveField(physics, noise_seed=noise_seed, topology_seed=topology_seed)
        if shape is not None:
            live = reshape(live, shape)
        fld = live.field
        p = physics
        n = p.n_units
        conns = list(fld.connections.values())
        index = {(e.source_id, e.target_id): i for i, e in enumerate(conns)}
        exc = [fld.units[e.source_id].excitatory and e.weight > 0 for e in conns]
        out_idx, out_ptr, in_idx, in_ptr = [], [0], [], [0]
        for u in range(n):
            out_idx += [index[e.source_id, e.target_id] for e in fld.outgoing[u]]
            out_ptr.append(len(out_idx))
            rows = [index[e.source_id, e.target_id] for e in fld.incoming[u]]
            in_idx += [i for i in rows if exc[i]]
            in_ptr.append(len(in_idx))
        ptr, units, times = draw_kicks(noise_seed, n, p.noise_rate_hz / 1000.0, total_ms)
        kind, gate, rule = 0, 0, [0.0] * 9 + [math.inf, 0.0, 0.0]
        if isinstance(mech, CoFiringPlasticity):
            r = mech.rule
            if not r.scaled or r.window_ms != 20.0:
                raise ValueError("fast.c has only the scaled co-firing rule, 20 ms window")
            kind, gate = 1, {"off": 0, "on": 1, "input": 2}[mech.gate]
            rule = [r.eta, r.window_ms, r.cap, math.inf, 0.0, math.inf, 1.0, 0.0, 1.0]
            rule += [math.inf, 0.0, 0.0]
        elif isinstance(mech, UsePlasticity):
            r = mech.rule
            kind, gate = 2, {"off": 0, "on": 1}[mech.gate]
            rule = [r.eta, r.window_ms, r.cap, r.tau_ms, r.hold, r.use_tau_ms]
            rule += [r.idle, r.input_tail_ms, r.idle if r.idle_use is None else r.idle_use]
            rule += [r.refill_ms, r.refill_hz, r.rival]
        phys = [p.inhibition, p.homeo_eta, p.homeo_target_hz, p.homeo_period_ms, p.homeo_min,
                p.homeo_max, p.fatigue_increment, p.fatigue_tau_ms, p.noise_current]  # fmt: skip
        self.n, self.m, self.total_ms, self.t = n, len(conns), total_ms, 0
        # an input names a receptor by its place in the row; from ``width`` on, a deeper unit
        # by its id (row * width + column). The runtime itself only takes input at receptors.
        inside = sorted(set(range(n)) - set(live.receptors))
        self.receptors = [*live.receptors, *inside]
        # learnable connections in the order Wiring and UsePlasticity use
        self.pick = np.array([index[k] for k in sorted(index) if exc[index[k]]])
        # how many rows from the receptors each of them starts (receptors are row 0)
        self.rows = np.array([fld.units[conns[i].source_id].y for i in self.pick])
        # how many columns to the right each of them reaches (0: straight, below 0: to the left)
        self.columns = np.array(
            [fld.units[conns[i].target_id].x - fld.units[conns[i].source_id].x for i in self.pick]
        )
        weight = [e.weight for e in conns]
        self.w0 = np.array(weight)[self.pick]
        self.lib = lib()
        self.ptr = ct.c_void_p(
            self.lib.sim_new(
                n, self.m, _d(phys), _d([fld.units[u].base_threshold for u in range(n)]),
                _i([e.source_id for e in conns]), _i([e.target_id for e in conns]), _d(weight),
                _d([e.delay_ms for e in conns]), _i(out_ptr), _i(out_idx), _i(in_ptr),
                _i(in_idx), total_ms, _i(ptr), _i(units), _d(times), kind, gate, _d(rule),
            )
        )  # fmt: skip

    def __del__(self) -> None:
        if getattr(self, "ptr", None):
            self.lib.sim_free(self.ptr)
            self.ptr = None

    def inject(self, schedule: Any) -> None:
        rows = list(schedule)
        off = [r[0] for r in rows]
        units = [self.receptors[r[1]] for r in rows]
        self.lib.sim_inject(self.ptr, len(rows), _d(off), _i(units), _d([r[2] for r in rows]))

    def set_tau(self, tau_ms: float) -> None:
        """Change the forgetting time constant while running (runtime: ``forget``)."""
        self.lib.sim_tau(self.ptr, ct.c_double(tau_ms))

    def switch(self, rule: Any) -> None:
        """Change what the runtime can change while running: forget, idle, count, refill."""
        used = rule.idle if rule.idle_use is None else rule.idle_use
        values = (rule.tau_ms, rule.idle, used, rule.refill_ms, rule.refill_hz)
        self.lib.sim_switch(self.ptr, *(ct.c_double(v) for v in values))

    def set_idle_growth(self, factor: np.ndarray) -> None:
        """Scale each learnable connection's growth while no input arrives (a test only)."""
        every = np.ones(self.m)
        every[self.pick] = factor
        self.lib.sim_grow(self.ptr, _d(every))

    def set_fading(self, factor: np.ndarray) -> None:
        """Scale each learnable connection's forgetting speed (a test only)."""
        every = np.ones(self.m)
        every[self.pick] = factor
        self.lib.sim_fadex(self.ptr, _d(every))

    def ledger(self) -> np.ndarray:
        """So far, per connection and in starting weights: grown, faded, handed back."""
        rows = np.zeros((3, self.m))
        self.lib.sim_ledger(self.ptr, *(r.ctypes.data_as(ct.c_void_p) for r in rows))
        return rows[:, self.pick] / self.w0

    def run(self, ms: int) -> np.ndarray:
        """Spikes per ms over the run; per-unit counts are left in ``self.counts``."""
        if self.t + ms > self.total_ms:
            raise ValueError("ran past the noise that was drawn")
        self.counts = np.zeros(self.n)
        trace = np.zeros(ms, dtype=np.int32)
        self.lib.sim_run(self.ptr, ms, _d(self.counts), _i(trace))
        self.t += ms
        return trace

    def _get(self) -> tuple[np.ndarray, ...]:
        w, use, co = np.zeros(self.m), np.zeros(self.m), np.zeros(self.m)
        base = np.zeros(self.n)
        self.lib.sim_get(self.ptr, _d(w), _d(use), _d(co), _d(base))
        return w[self.pick], use[self.pick], co[self.pick], base

    def rel(self) -> np.ndarray:
        """Excitatory weights as a multiple of where they started."""
        return self._get()[0] / self.w0

    def cofired(self) -> np.ndarray:
        """How often each connection's ends fired together so far (counted for every arm)."""
        return self._get()[2]

    def used(self) -> np.ndarray:
        """Each connection's record of use, as the rule counts it (what makes it hard to forget)."""
        return self._get()[1]

    def twin(self) -> FastLive:
        """A copy of this moment, noise to come included, that no longer learns."""
        twin = object.__new__(FastLive)
        twin.__dict__.update(self.__dict__)
        twin.ptr = ct.c_void_p(self.lib.sim_clone(self.ptr))
        self.lib.sim_gate(twin.ptr, 0)
        return twin

    def set_rel(self, rel: np.ndarray) -> None:
        """Replace the learnable weights, as multiples of where they started (a test only)."""
        every = np.zeros(self.m)
        self.lib.sim_get(self.ptr, _d(every), *(_d(np.zeros(k)) for k in (self.m, self.m, self.n)))
        every[self.pick] = self.w0 * rel
        self.lib.sim_weights(self.ptr, _d(every))

    def probe(self, schedule: Any, ms: int) -> np.ndarray:
        """Spikes per unit of a frozen copy given an input; the life itself is not touched."""
        twin = self.twin()
        twin.inject(schedule)
        twin.run(ms)
        return twin.counts
