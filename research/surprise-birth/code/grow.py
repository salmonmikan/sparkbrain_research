"""Python side of grow.c: the runtime's field with learning, where units can be born and die.

``Growing`` starts from a fresh ``LiveField``. With no birth it fires spike for spike like
``LiveField`` with ``UsePlasticity`` (test_grow.py). The library is compiled on first use
into the system temp folder with ``cc`` (set ``CC`` to change it).
"""

from __future__ import annotations

import ctypes as ct
import hashlib
import os
import subprocess
import sys
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2] / "src")]

from sparkbrain.runtime import FieldPhysics, LiveField, UseRule  # noqa: E402

SOURCE = HERE / "grow.c"
SPARE = 256  # room for this many born units at once
SPARE_LINKS = SPARE * 16
_lib: Any = None


def lib() -> Any:
    global _lib
    if _lib is None:
        tag = hashlib.sha256(SOURCE.read_bytes()).hexdigest()[:16]
        out = Path(tempfile.gettempdir()) / f"sparkbrain-grow-{os.getuid()}-{tag}.so"
        if not out.exists():
            tmp = out.with_suffix(f".{os.getpid()}")
            cmd = [os.environ.get("CC", "cc"), "-O2", "-ffp-contract=off", "-shared", "-fPIC"]
            subprocess.run([*cmd, "-o", str(tmp), str(SOURCE), "-lm"], check=True)
            tmp.replace(out)
        _lib = ct.CDLL(str(out))
        _lib.sim_new.restype = _lib.sim_clone.restype = ct.c_void_p
    return _lib


def _d(a: Any) -> Any:
    return np.ascontiguousarray(a, dtype=np.float64).ctypes.data_as(ct.c_void_p)


def _i(a: Any) -> Any:
    return np.ascontiguousarray(a, dtype=np.int32).ctypes.data_as(ct.c_void_p)


@lru_cache(maxsize=8)
def kicks(noise_seed: int, n: int, prob: float, total_ms: int) -> tuple[Any, Any, Any]:
    """The kicks LiveField.step would draw, then those for born units from their own stream."""
    rng = np.random.default_rng(noise_seed)
    more = np.random.default_rng([noise_seed, 0xB0])
    ptr, units, times = [0], [], []
    for ms in range(total_ms):
        hit = np.nonzero(rng.random(n) < prob)[0]
        for u, frac in zip(hit, rng.random(len(hit)), strict=True):
            units.append(int(u))
            times.append(ms + float(frac))
        for u in np.nonzero(more.random(SPARE) < prob)[0]:
            units.append(n + int(u))
            times.append(ms + float(more.random()))
        ptr.append(len(units))
    return (np.array(ptr, dtype=np.int32), np.array(units, dtype=np.int32), np.array(times))


class Growing:
    """One continuous timeline. ``learn`` None or the runtime's ``UseRule``."""

    def __init__(
        self,
        noise_seed: int,
        total_ms: int,
        learn: UseRule | None = None,
        physics: FieldPhysics | None = None,
        topology_seed: int = 41,
    ) -> None:
        p = self.physics = physics or FieldPhysics()
        live = LiveField(p, noise_seed=noise_seed, topology_seed=topology_seed)
        fld, n = live.field, p.n_units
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
        rule = [0.0] * 7
        if learn is not None:
            r = learn
            tau = r.tau_ms / r.forget if r.forget else float("inf")
            rule = [r.eta, r.window_ms, r.cap, tau, r.hold, r.idle, r.input_tail_ms]
        phys = [p.inhibition, p.homeo_eta, p.homeo_target_hz, p.homeo_period_ms, p.homeo_min,
                p.homeo_max, p.fatigue_increment, p.fatigue_tau_ms, p.noise_current]  # fmt: skip
        self.n, self.m, self.total_ms, self.t = n, len(conns), total_ms, 0
        self.shift = 0  # field time at which this copy's clock starts
        self.receptors = list(live.receptors)
        self.excitatory = np.array([fld.units[u].excitatory for u in range(n)])
        self.exc = np.array(exc)
        self.w0 = np.array([e.weight for e in conns])
        self._kicks = kicks(noise_seed, n, p.noise_rate_hz / 1000.0, total_ms)  # kept alive
        ptr, units, times = self._kicks
        self.lib = lib()
        self.ptr = ct.c_void_p(
            self.lib.sim_new(
                n, self.m, n + SPARE, self.m + SPARE_LINKS, _d(phys),
                _d([fld.units[u].base_threshold for u in range(n)]),
                _i([e.source_id for e in conns]), _i([e.target_id for e in conns]), _d(self.w0),
                _d([e.delay_ms for e in conns]), _i(out_ptr), _i(out_idx), _i(in_ptr), _i(in_idx),
                _i(ptr), _i(units), _d(times), int(learn is not None), _d(rule),
            )
        )  # fmt: skip

    def __del__(self) -> None:
        if getattr(self, "ptr", None):
            self.lib.sim_free(self.ptr)
            self.ptr = None

    def inject(self, schedule: Any) -> None:
        rows = list(schedule)
        units = [self.receptors[r[1]] for r in rows]
        off, cur = [r[0] for r in rows], [r[2] for r in rows]
        self.lib.sim_inject(self.ptr, len(rows), _d(off), _i(units), _d(cur))

    def run(self, ms: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Spikes of the run: time, unit, and how much of the threshold came from inside."""
        if self.t + ms > self.total_ms:
            raise ValueError("ran past the noise that was drawn")
        room = 400 * ms + 200
        t, u, own = np.empty(room), np.empty(room, dtype=np.int32), np.empty(room)
        k = self.lib.sim_run(self.ptr, ms, room, _d(t), _i(u), _d(own))
        if k < 0:
            raise RuntimeError("too many spikes")
        self.t += ms
        return t[:k] - self.shift, u[:k].copy(), own[:k].copy()

    def birth(
        self,
        inp: tuple[Any, Any, Any],
        out: tuple[Any, Any, Any],
        *,
        threshold: float,
        homeo: bool,
        apart: bool,
        fade: float = 18.0,
    ) -> int:
        """A new unit. inp / out are (units, weights, delays). Negative if there is no room."""
        return int(
            self.lib.sim_birth(
                self.ptr, ct.c_double(threshold), ct.c_double(fade), int(homeo), int(apart),
                len(inp[0]), _i(inp[0]), _d(inp[1]), _d(inp[2]),
                len(out[0]), _i(out[0]), _d(out[1]), _d(out[2]),
            )
        )  # fmt: skip

    def hit(self, unit: int, targets: Any) -> None:
        self.lib.sim_hit(self.ptr, unit, len(targets), _i(targets))

    def hit_faded(self, unit: int, targets: Any, much: float, flat: float) -> None:
        """``hit``, but the more a link had faded, the harder to forget it becomes."""
        args = (ct.c_double(much), ct.c_double(flat))
        self.lib.sim_hit_faded(self.ptr, unit, len(targets), _i(targets), *args)

    def used(self, unit: int, use: float) -> None:
        """Its links out are from now on as hard to forget as after this many hits."""
        self.lib.sim_used(self.ptr, unit, ct.c_double(use))

    def slower(self, times: float) -> None:
        """The links out of born units fade this many times slower."""
        self.lib.sim_slower(self.ptr, ct.c_double(times))

    def retune(self, unit: int, threshold: float, fade: float, much: float) -> None:
        """The unit fires on other terms from now on (``much``: its links in, times this)."""
        args = (ct.c_double(threshold), ct.c_double(fade), ct.c_double(much))
        self.lib.sim_retune(self.ptr, unit, *args)

    def rewire(self, unit: int, inp: tuple[Any, Any, Any], lag: float) -> None:
        """The unit listens to other units (units, weights, delays) from now on."""
        args = (len(inp[0]), _i(inp[0]), _d(inp[1]), _d(inp[2]), ct.c_double(lag))
        if self.lib.sim_rewire(self.ptr, unit, *args) < 0:
            raise RuntimeError("no room for links")

    def keep_by_hits(self, on: bool) -> None:
        self.lib.sim_by_hit(self.ptr, int(on))

    def death(self, unit: int) -> None:
        self.lib.sim_death(self.ptr, unit)

    def pushed(self) -> np.ndarray:
        """How hard the field itself is pushing each of its units right now."""
        out = np.zeros(self.n + SPARE)
        self.lib.sim_push(self.ptr, _d(out))
        return out[: self.n]

    def state(self) -> dict[str, np.ndarray]:
        m, n = self.m + SPARE_LINKS, self.n + SPARE
        w, use, base = np.zeros(m), np.zeros(m), np.zeros(n)
        src, dst, alive = np.zeros(m, np.int32), np.zeros(m, np.int32), np.zeros(n, np.int8)
        args = [a.ctypes.data_as(ct.c_void_p) for a in (w, use, base, src, dst, alive)]
        self.lib.sim_get(self.ptr, *args)
        return {"w": w, "use": use, "base": base, "src": src, "dst": dst, "alive": alive}

    def frozen(self, noise_seed: int, ms: int) -> Growing:
        """A copy that no longer learns, with other noise, to try something on."""
        twin = object.__new__(Growing)
        twin.__dict__.update(self.__dict__)
        twin.ptr = ct.c_void_p(self.lib.sim_clone(self.ptr))
        self.lib.sim_learn(twin.ptr, 0)
        twin.reseed(noise_seed, ms)
        return twin

    def reseed(self, noise_seed: int, ms: int) -> None:
        p = self.physics
        self._kicks = kicks(noise_seed, self.n, p.noise_rate_hz / 1000.0, ms)
        self.lib.sim_noise(
            self.ptr, *(f(a) for f, a in zip((_i, _i, _d), self._kicks, strict=True))
        )
        self.shift, self.t, self.total_ms = self.shift + self.t, 0, ms
