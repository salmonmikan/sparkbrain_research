"""Python side of field.c: a running field into which Sparks are born all alike.

``Field`` is a life or a lab. ``State`` is what can be carried from a life into a lab: the
connection weights and each unit's own two properties (threshold and hold time, the membrane time
constant). Adapted from spark-differentiation/code/field.py. The library is compiled on first use
with ``cc``.
"""

from __future__ import annotations

import ctypes as ct
import hashlib
import math
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "src"))

from sparkbrain.runtime import FieldPhysics, LiveField  # noqa: E402

SOURCE = HERE / "field.c"
_lib: Any = None


def lib() -> Any:
    global _lib
    if _lib is None:
        tag = hashlib.sha256(SOURCE.read_bytes()).hexdigest()[:16]
        out = Path(tempfile.gettempdir()) / f"sparkbrain-alike-{os.getuid()}-{tag}.so"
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


@lru_cache(maxsize=64)
def kicks(noise_seed: int, n: int, prob: float, total_ms: int) -> tuple[Any, Any, Any]:
    """The kicks LiveField.step would draw."""
    rng = np.random.default_rng(noise_seed)
    ptr, units, times = [0], [], []
    for ms in range(total_ms):
        hit = np.nonzero(rng.random(n) < prob)[0]
        for u, frac in zip(hit, rng.random(len(hit)), strict=True):
            units.append(int(u))
            times.append(ms + float(frac))
        ptr.append(len(units))
    return ptr, np.array(units, dtype=np.int32), np.array(times)


@dataclass(frozen=True)
class Born:
    """Sparks added to the grid. All get the same threshold, hold time, number of inputs and
    outputs and weights; where in the grid they sit, and which of the units around they listen to
    and talk to, is drawn by lot. What a Spark sends is ``weight_out`` x its own ``side`` (-1 to
    1); ``weight_out`` itself does not learn, nor do the inputs if ``fixed_in``. ``more_sources``
    and ``more_targets``: partners a Spark could have but is born without (weight 0)."""

    sources: tuple[tuple[int, ...], ...]
    targets: tuple[tuple[int, ...], ...]
    weight_in: float
    weight_out: float
    delay_ms: float = 3.0
    threshold: float = 0.60
    fixed_in: bool = False
    more_sources: tuple[tuple[int, ...], ...] = ()
    more_targets: tuple[tuple[int, ...], ...] = ()


@dataclass(frozen=True)
class Net:
    """The wiring a field starts with, as arrays. Units ``n_grid`` and up are the born Sparks."""

    n: int
    n_grid: int
    src: np.ndarray
    dst: np.ndarray
    w: np.ndarray
    delay: np.ndarray
    base: np.ndarray
    excit: np.ndarray
    receptors: tuple[int, ...]
    out_ptr: np.ndarray
    out_idx: np.ndarray
    in_ptr: np.ndarray
    in_idx: np.ndarray

    @property
    def born(self) -> np.ndarray:
        return np.arange(self.n_grid, self.n)


@lru_cache(maxsize=16)
def net(topology: int, gain: float = 3.0, born: Born | None = None) -> Net:
    live = LiveField(FieldPhysics(exc_gain=gain), noise_seed=0, topology_seed=topology)
    fld = live.field
    n = len(fld.units)
    conns = list(fld.connections.values())
    rows = [(e.source_id, e.target_id, e.weight, e.delay_ms) for e in conns]
    base = [fld.units[u].base_threshold for u in range(n)]
    excit = [fld.units[u].excitatory for u in range(n)]
    grid, fixed = n, set()
    for k, (sources, targets) in enumerate(zip(born.sources, born.targets, strict=True)
                                           if born else ()):  # fmt: skip
        if born.fixed_in:
            fixed |= set(range(len(rows), len(rows) + len(sources)))
        rows += [(s, n, born.weight_in, born.delay_ms) for s in sources]
        fixed |= set(range(len(rows), len(rows) + len(targets)))
        rows += [(n, t, born.weight_out, born.delay_ms) for t in targets]
        more = [(s, n, 0.0, born.delay_ms) for v in born.more_sources[k : k + 1] for s in v]
        more += [(n, t, 0.0, born.delay_ms) for v in born.more_targets[k : k + 1] for t in v]
        fixed |= set(range(len(rows), len(rows) + len(more)))
        rows += more
        base.append(born.threshold)
        excit.append(True)
        n += 1
    out: list[list[int]] = [[] for _ in range(n)]
    into: list[list[int]] = [[] for _ in range(n)]
    for i, (s, t, w, _) in enumerate(rows):
        out[s].append(i)
        if excit[s] and w > 0 and i not in fixed:
            into[t].append(i)
    if born is None:  # the runtime's own order, so that firing is identical
        index = {(e.source_id, e.target_id): i for i, e in enumerate(conns)}
        out = [[index[e.source_id, e.target_id] for e in fld.outgoing[u]] for u in range(n)]
        into = [[i for e in fld.incoming[u]
                 if excit[rows[i := index[e.source_id, e.target_id]][0]] and rows[i][2] > 0]
                for u in range(n)]  # fmt: skip
    else:
        out = [sorted(r, key=lambda i: (rows[i][3], rows[i][1])) for r in out]
    ptr = [np.cumsum([0, *map(len, side)]) for side in (out, into)]
    return Net(
        n, grid, *(np.array([r[k] for r in rows]) for k in range(4)), np.array(base),
        np.array(excit), tuple(live.receptors), ptr[0],
        np.concatenate(out).astype(int), ptr[1], np.concatenate(into).astype(int),
    )  # fmt: skip


@dataclass(frozen=True)
class Rule:
    """What may change in a life. ``wire``: the refill set of use-dependent-forgetting (C049-)."""

    wire: bool = True
    threshold: bool = True  # homeostasis, on in the runtime by default
    hold: bool = False  # a born Spark's own hold time follows its inputs
    hold_eta: float = 0.05
    hold_kappa: float = 2.0
    hold_lo: float = 4.0
    hold_hi: float = 80.0
    hold_window: float = 100.0  # how far back the rule looks; 0: only as far as the Spark holds
    hold_idle: float = 0.01  # how much a spike counts while no input is given, as for the wires
    side: bool = False  # which way a born Spark pushes follows its experience
    side_eta: float = 0.01
    side_window: float = 15.0


#        eta window cap tau hold use_tau idle tail idle_use refill_ms refill_hz
WIRE = (0.10, 20.0, 3.0, 10_000.0, 1.0, math.inf, 0.01, 50.0, 0.0, 1000.0, 4.0)


@dataclass
class State:
    w: np.ndarray
    base: np.ndarray
    tau: np.ndarray
    side: np.ndarray


class Field:
    def __init__(self, wiring: Net, noise_seed: int, total_ms: int, rule: Rule,
                 inhibition: float = 4.0) -> None:  # fmt: skip
        p = FieldPhysics()
        self.net, self.n, self.m = wiring, wiring.n, len(wiring.w)
        self.total_ms, self.t = total_ms, 0
        ptr, units, times = kicks(noise_seed, self.n, p.noise_rate_hz / 1000.0, total_ms)
        eta = p.homeo_eta if rule.threshold else 0.0
        phys = [inhibition, eta, p.homeo_target_hz, p.homeo_period_ms, p.homeo_min,
                p.homeo_max, p.fatigue_increment, p.fatigue_tau_ms, p.noise_current]  # fmt: skip
        self.lib = lib()
        w = wiring
        self.ptr = ct.c_void_p(
            self.lib.sim_new(
                self.n, self.m, _d(phys), _d(w.base), _i(w.src), _i(w.dst), _d(w.w),
                _d(w.delay), _i(w.out_ptr), _i(w.out_idx), _i(w.in_ptr), _i(w.in_idx),
                total_ms, _i(ptr), _i(units), _d(times), 2 if rule.wire else 0,
                1 if rule.wire else 0, _d(WIRE),
            )
        )  # fmt: skip
        self.lib.sim_field(self.ptr, w.n_grid)
        if rule.hold:
            on = np.arange(self.n) >= w.n_grid
            values = (rule.hold_eta, rule.hold_kappa, rule.hold_lo, rule.hold_hi,
                      rule.hold_idle, rule.hold_window)
            self.lib.sim_own(self.ptr, *(ct.c_double(v) for v in values), _i(on))

        if rule.side:
            on = np.arange(self.n) >= w.n_grid
            self.lib.sim_side_rule(self.ptr, ct.c_double(rule.side_eta),
                                   ct.c_double(rule.side_window), _i(on))

    def __del__(self) -> None:
        if getattr(self, "ptr", None):
            self.lib.sim_free(self.ptr)
            self.ptr = None

    def clone(self) -> Field:
        twin = object.__new__(Field)
        twin.__dict__.update(self.__dict__)
        twin.ptr = ct.c_void_p(self.lib.sim_clone(self.ptr))
        return twin

    def poke(self, receptors: Any, current: float = 1.2, step_ms: float = 0.0) -> None:
        """Touch the receptors at once, or one after the other every ``step_ms``."""
        units = [self.net.receptors[r] for r in receptors]
        k = len(units)
        off = [i * step_ms for i in range(k)]
        self.lib.sim_inject(self.ptr, k, _d(off), _i(units), _d([current] * k))

    def kick(self, unit: int, current: float = 50.0) -> None:
        self.lib.sim_inject(self.ptr, 1, _d([0.0]), _i([unit]), _d([current]))

    def side(self, side: np.ndarray) -> None:
        self.lib.sim_set_side(self.ptr, _d(side))

    def hold(self, tau: np.ndarray) -> None:
        self.lib.sim_mtau(self.ptr, _d(tau))

    def note_partners(self, window_ms: float) -> None:
        self.lib.sim_near(self.ptr, ct.c_double(window_ms))

    def partners(self) -> tuple[np.ndarray, np.ndarray]:
        """Per connection, since the last call: how often its source fired shortly before its
        target, and its target shortly before its source."""
        before, after = np.zeros(self.m), np.zeros(self.m)
        self.lib.sim_get_near(self.ptr, _d(before), _d(after))
        return before, after

    def set_weights(self, w: np.ndarray) -> None:
        now = self.state()
        self.lib.sim_set(self.ptr, _d(w), _d(now.base), _d(now.tau))

    def run(self, ms: int) -> np.ndarray:
        """Spikes per unit over the run; the field's spikes per ms are left in ``trace``."""
        if self.t + ms > self.total_ms:
            raise ValueError("ran past the noise that was drawn")
        counts, self.trace = np.zeros(self.n), np.zeros(ms, dtype=np.int32)
        self.lib.sim_run(self.ptr, ms, _d(counts), _i(self.trace))
        self.t += ms
        return counts

    def state(self) -> State:
        s = State(np.zeros(self.m), np.zeros(self.n), np.zeros(self.n), np.zeros(self.n))
        self.lib.sim_state(self.ptr, _d(s.w), _d(s.base), _d(s.tau))
        self.lib.sim_get_side(self.ptr, _d(s.side))
        return s

    def load(self, s: State) -> None:
        self.lib.sim_set(self.ptr, _d(s.w), _d(s.base), _d(s.tau))
        self.lib.sim_set_side(self.ptr, _d(s.side))

    def mute(self, units: Any) -> None:
        flags = np.zeros(self.n, dtype=np.int32)
        flags[list(units)] = 1
        self.lib.sim_mute(self.ptr, _i(flags))
