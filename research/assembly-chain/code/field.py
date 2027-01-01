"""Python side of field.c: the runtime's field, spike-for-spike the same, with branches.

``Field`` starts from a fresh ``LiveField``. ``branch()`` copies the running field (same
state, same coming noise), so one moment can be continued with and without an input, or
with connections cut. Compiled on first use into the system temp folder with ``cc``.
"""

from __future__ import annotations

import ctypes as ct
import hashlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from sparkbrain.runtime import FieldPhysics, LiveField  # noqa: E402
from sparkbrain.v04.topology import Connection  # noqa: E402

SOURCE = Path(__file__).with_name("field.c")
_lib: Any = None


def lib() -> Any:
    global _lib
    if _lib is None:
        tag = hashlib.sha256(SOURCE.read_bytes()).hexdigest()[:16]
        out = Path(tempfile.gettempdir()) / f"sparkbrain-chain-{os.getuid()}-{tag}.so"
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


def draw_kicks(seed: int, n: int, prob: float, total_ms: int) -> tuple[np.ndarray, ...]:
    """The same kicks ``LiveField.step`` would draw."""
    rng = np.random.default_rng(seed)
    ptr, units, times = [0], [], []
    for ms in range(total_ms):
        kicks = np.nonzero(rng.random(n) < prob)[0]
        for u, frac in zip(kicks, rng.random(len(kicks)), strict=True):
            units.append(int(u))
            times.append(ms + float(frac))
        ptr.append(len(units))
    return np.array(ptr, np.int32), np.array(units, np.int32), np.array(times, np.float64)


class Field:
    def __init__(
        self,
        physics: FieldPhysics,
        noise_seed: int,
        total_ms: int,
        topology_seed: int = 41,
        extra: Any = (),
    ) -> None:
        """``extra``: more connections (source, target, weight, delay in ms), after the others."""
        live = LiveField(physics, noise_seed=noise_seed, topology_seed=topology_seed)
        fld, p, n = live.field, physics, physics.n_units
        out: list[list[Any]] = [list(fld.outgoing[u]) for u in range(n)]
        for s, t, w, delay in extra:
            out[int(s)].append(Connection(int(s), int(t), float(w), float(delay)))
        edges = [e for row in out for e in row]
        out_ptr = np.cumsum([0] + [len(row) for row in out])
        self.n, self.total_ms, self.t = n, total_ms, 0
        self.src = np.array([e.source_id for e in edges])
        self.dst = np.array([e.target_id for e in edges])
        self.w = np.array([e.weight for e in edges])
        self.receptors = live.receptors
        self.noise = draw_kicks(noise_seed, n, p.noise_rate_hz / 1000.0, total_ms)
        ptr, units, times = self.noise
        phys = [p.inhibition, p.homeo_eta, p.homeo_target_hz, p.homeo_period_ms, p.homeo_min,
                p.homeo_max, p.fatigue_increment, p.fatigue_tau_ms, p.noise_current]  # fmt: skip
        self.ptr = ct.c_void_p(
            lib().sim_new(
                n, len(edges), _d(phys), _d([fld.units[u].base_threshold for u in range(n)]),
                _i(out_ptr), _i(self.dst), _d(self.w), _d([e.delay_ms for e in edges]),
                total_ms, _i(ptr), _i(units), _d(times),
            )
        )  # fmt: skip

    def __del__(self) -> None:
        if getattr(self, "ptr", None):
            lib().sim_free(self.ptr)
            self.ptr = None

    def branch(self) -> Field:
        twin = object.__new__(Field)
        twin.__dict__.update(self.__dict__)  # shares the drawn noise, which nobody writes to
        twin.ptr = ct.c_void_p(lib().sim_clone(self.ptr))
        return twin

    def cut(self, keep: np.ndarray) -> None:
        """Keep only these connections from now on (bool per connection)."""
        lib().sim_weights(self.ptr, _d(np.where(keep, self.w, 0.0)))

    def fatigue(self, per_spike: float) -> None:
        """From now on, each spike raises its unit's threshold by this much."""
        lib().sim_fatigue(self.ptr, ct.c_double(per_spike))

    def use_noise(self, noise: tuple[np.ndarray, ...]) -> None:
        """From now on, get another draw of random kicks (from ``draw_kicks``)."""
        ptr, units, times = noise
        self.noise = noise  # C only points at these arrays, so keep them alive
        lib().sim_noise(self.ptr, self.total_ms, _i(ptr), _i(units), _d(times))

    def inject(self, schedule: Any) -> None:
        rows = list(schedule)
        units = [self.receptors[r[1]] for r in rows]
        off, cur = [r[0] for r in rows], [r[2] for r in rows]
        lib().sim_inject(self.ptr, len(rows), _d(off), _i(units), _d(cur))

    def run(self, ms: int) -> tuple[np.ndarray, np.ndarray]:
        """Advance; return spike times (ms, field time) and units."""
        if self.t + ms > self.total_ms:
            raise ValueError("ran past the noise that was drawn")
        cap = self.n * (ms // 3 + 2)
        t, u = np.empty(cap), np.empty(cap, np.int32)
        k = lib().sim_run(self.ptr, ms, cap, t.ctypes.data_as(ct.c_void_p),
                          u.ctypes.data_as(ct.c_void_p))  # fmt: skip
        if k < 0:
            raise RuntimeError("spike buffer overflow")
        self.t += ms
        return t[:k].copy(), u[:k].copy()
