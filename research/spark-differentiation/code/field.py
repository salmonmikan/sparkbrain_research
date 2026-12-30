"""Python side of field.c: a running field whose units have properties of their own.

``Field`` is a life or a lab. A life starts from a fresh ``LiveField``; ``State`` is what can
be carried from a life into a lab: the connection weights and each unit's own two properties
(threshold and membrane time constant). The library is compiled on first use with ``cc``.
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
        out = Path(tempfile.gettempdir()) / f"sparkbrain-spark-{os.getuid()}-{tag}.so"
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
class Newborns:
    """Units born into a running field, two copies (twins) of each kind.

    Copies have the same inputs, outputs, weights, delays and threshold; only the noise each
    unit gets for itself differs. ``rival`` < 0 lets the two copies of a kind quiet each other.
    """

    sources: tuple[tuple[int, ...], ...]  # one row per kind
    targets: tuple[tuple[int, ...], ...]
    weight_in: float
    weight_out: float
    delay_ms: float = 3.0
    threshold: float = 0.80
    rival: float = 0.0


@dataclass(frozen=True)
class Rivals:
    """Units of the grid that quiet each other: each unit (no receptors) with the ``k`` others
    whose excitatory inputs at the start are most alike (cosine), both ways. ``scatter`` lays the
    same net over units drawn at random: as many links, as strong, but not between likes."""

    k: int = 4
    weight: float = -1.0
    delay_ms: float = 1.0
    scatter: bool = False


@dataclass(frozen=True)
class Net:
    """The wiring a field starts with, as arrays. Units ``n_grid`` and up are newborns."""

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
    rival: np.ndarray  # which connections are those of ``Rivals``


def alike(rows: list[tuple[int, int, float, float]], excit: list[bool], n: int) -> np.ndarray:
    """Units x units: how alike their excitatory inputs are, 0 to 1."""
    x = np.zeros((n, n))
    for s, t, w, _ in rows:
        if excit[s] and w > 0:
            x[t, s] += w
    size = np.linalg.norm(x, axis=1, keepdims=True)
    x /= np.where(size > 0, size, 1.0)
    return x @ x.T


def rival_pairs(like: np.ndarray, units: np.ndarray, rule: Rivals, seed: int) -> np.ndarray:
    pairs = set()
    for u in units:
        near = sorted((int(v) for v in units if v != u), key=lambda v: (-like[u, v], v))
        pairs |= {(min(u, v), max(u, v)) for v in near[: rule.k]}
    out = np.array(sorted(pairs), dtype=int)
    if rule.scatter:
        to = np.arange(len(like))
        to[units] = np.random.default_rng([seed, 11]).permutation(units)
        out = to[out]
    return out


@lru_cache(maxsize=16)
def net(topology: int, gain: float = 3.0, born: Newborns | None = None,
        rivals: Rivals | None = None) -> Net:  # fmt: skip
    live = LiveField(FieldPhysics(exc_gain=gain), noise_seed=0, topology_seed=topology)
    fld = live.field
    n = len(fld.units)
    conns = list(fld.connections.values())
    rows = [(e.source_id, e.target_id, e.weight, e.delay_ms) for e in conns]
    base = [fld.units[u].base_threshold for u in range(n)]
    excit = [fld.units[u].excitatory for u in range(n)]
    grid, plain = n, len(rows)
    if rivals:
        units = np.setdiff1d(np.arange(n), live.receptors)
        for a, b in rival_pairs(alike(rows, excit, n), units, rivals, topology).tolist():
            rows += [(a, b, rivals.weight, rivals.delay_ms), (b, a, rivals.weight, rivals.delay_ms)]
    rival = np.arange(plain, len(rows))
    for k in range(2 * len(born.sources) if born else 0):
        rows += [(s, n, born.weight_in, born.delay_ms) for s in born.sources[k // 2]]
        rows += [(n, t, born.weight_out, born.delay_ms) for t in born.targets[k // 2]]
        if born.rival:
            rows.append((n, grid + (k ^ 1), born.rival, 1.0))
        base.append(born.threshold)
        excit.append(True)
        n += 1
    out: list[list[int]] = [[] for _ in range(n)]
    into: list[list[int]] = [[] for _ in range(n)]
    for i, (s, t, w, _) in enumerate(rows):
        out[s].append(i)
        if excit[s] and w > 0:
            into[t].append(i)
    if born is None and rivals is None:  # the runtime's own order, so that firing is identical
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
        np.concatenate(out).astype(int), ptr[1], np.concatenate(into).astype(int), rival,
    )  # fmt: skip


@dataclass(frozen=True)
class Rule:
    """What may change in a life. ``wire``: the refill set of use-dependent-forgetting (C049-)."""

    wire: bool = True
    threshold: bool = True  # homeostasis, on in the runtime by default
    tau: bool = False  # the own time constant follows the unit's inputs
    tau_eta: float = 0.01
    tau_kappa: float = 4.0
    tau_lo: float = 6.0
    tau_hi: float = 54.0
    tau_window: float = 100.0
    use_fade_ms: float = math.inf  # how fast the count of uses fades; inf: it only grows


#        eta window cap tau hold use_tau idle tail idle_use refill_ms refill_hz
WIRE = (0.10, 20.0, 3.0, 10_000.0, 1.0, math.inf, 0.01, 50.0, 0.0, 1000.0, 4.0)


@dataclass
class State:
    w: np.ndarray
    base: np.ndarray
    tau: np.ndarray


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
                1 if rule.wire else 0, _d((*WIRE[:5], rule.use_fade_ms, *WIRE[6:])),
            )
        )  # fmt: skip
        if rule.tau:
            values = (rule.tau_eta, rule.tau_kappa, rule.tau_lo, rule.tau_hi, rule.tau_window)
            self.lib.sim_own(self.ptr, *(ct.c_double(v) for v in values))

    def __del__(self) -> None:
        if getattr(self, "ptr", None):
            self.lib.sim_free(self.ptr)
            self.ptr = None

    def clone(self) -> Field:
        twin = object.__new__(Field)
        twin.__dict__.update(self.__dict__)
        twin.ptr = ct.c_void_p(self.lib.sim_clone(self.ptr))
        return twin

    def poke(self, receptors: Any, current: float = 1.2) -> None:
        self.kick([self.net.receptors[r] for r in receptors], current)

    def kick(self, units: Any, current: float) -> None:
        units = list(units)
        self.lib.sim_inject(self.ptr, len(units), _d([0.0] * len(units)), _i(units),
                            _d([current] * len(units)))  # fmt: skip

    def run(self, ms: int) -> np.ndarray:
        """Spikes per unit over the run; the field's spikes per ms are left in ``trace``."""
        if self.t + ms > self.total_ms:
            raise ValueError("ran past the noise that was drawn")
        counts, self.trace = np.zeros(self.n), np.zeros(ms, dtype=np.int32)
        self.lib.sim_run(self.ptr, ms, _d(counts), _i(self.trace))
        self.t += ms
        return counts

    def state(self) -> State:
        s = State(np.zeros(self.m), np.zeros(self.n), np.zeros(self.n))
        self.lib.sim_state(self.ptr, _d(s.w), _d(s.base), _d(s.tau))
        return s

    def load(self, s: State) -> None:
        self.lib.sim_set(self.ptr, _d(s.w), _d(s.base), _d(s.tau))

    def use(self, value: np.ndarray | None = None) -> np.ndarray:
        """How often each connection was used, which is what keeps it from being cut back;
        with ``value``, set it first."""
        if value is not None:
            self.lib.sim_set_use(self.ptr, _d(value))
        out = np.zeros(self.m)
        self.lib.sim_use(self.ptr, _d(out))
        return out

    def young(self, until: np.ndarray, firm: float) -> None:
        """Until when (ms of the field) each connection is ``firm`` times as hard to cut back."""
        self.lib.sim_young(self.ptr, _d(until), ct.c_double(firm))

    def mute(self, units: Any) -> None:
        flags = np.zeros(self.n, dtype=np.int32)
        flags[list(units)] = 1
        self.lib.sim_mute(self.ptr, _i(flags))

    def try_units(self, units: Any, a: Any, b: Any, ms: int, current: float = 1.2,
                  kick: float = 50.0) -> np.ndarray:  # fmt: skip
        """Per unit, what all others fire in ``ms``: after one extra spike of the unit, and with
        the unit silent after a poke at ``a``, at ``b`` and without one. For frozen fields."""
        a, b = ([self.net.receptors[r] for r in place] for place in (a, b))
        out = np.zeros((len(units), 4))
        self.lib.lab_units(self.ptr, len(units), _i(units), len(a), _i(a), len(b), _i(b),
                           ct.c_double(current), ct.c_double(kick), ms,
                           out.ctypes.data_as(ct.c_void_p))  # fmt: skip
        return out
