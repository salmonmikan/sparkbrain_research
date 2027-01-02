"""One life of today's runtime, fast: ``LiveField`` + ``UsePlasticity`` + ``SurpriseBirth``.

``Life`` does what ``python -m sparkbrain.runtime`` does with the settings of an arm: the same
spikes, weights and Sparks (test_life.py runs both side by side). The field is field.c, what
Sparks do at a touch is the runtime's birth.py written again below. Nothing in ``src/`` is
changed or replaced. The library is compiled on first use into the temp folder with ``cc``.
"""

from __future__ import annotations

import copy
import ctypes as ct
import hashlib
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(ROOT / "src")]

from sparkbrain.runtime import (  # noqa: E402
    RECOMMENDED,
    BirthRule,
    FieldPhysics,
    LiveField,
    SurpriseBirth,
    UsePlasticity,
    UseRule,
)
from sparkbrain.runtime.birth import Cue, _same  # noqa: E402

SOURCE = HERE / "field.c"
SPARE = 256  # BirthRule.room
CURRENT, GAP = 3.0, 24  # of ``pair``
WINDOW = 200  # ms over which LiveLoop's runaway guard looks
Pair = tuple[tuple[int, ...], tuple[int, ...]]


@dataclass(frozen=True)
class Arm:
    flags: str  # what to type after ``python -m sparkbrain.runtime``
    rule: UseRule | None = None
    birth: bool = False  # with reuse

    def mechanisms(self) -> list[Any]:
        use = [UsePlasticity(self.rule)] if self.rule else []
        return use + ([SurpriseBirth(birth="surprise", reuse="on")] if self.birth else [])


BIRTH = " --birth surprise --reuse on"
ARMS = {
    "plain": Arm(""),
    "learn": Arm("--learn use", RECOMMENDED),
    "full": Arm("--learn use" + BIRTH, UseRule(), True),
    "slow": Arm("--learn use --forget 0.25" + BIRTH, UseRule(forget=0.25), True),
    "refill": Arm("--learn use --idle 0.01 --forget 0.5 --count input --refill 4" + BIRTH,
                  RECOMMENDED, True),
}  # fmt: skip
_lib: Any = None


def lib() -> Any:
    global _lib
    if _lib is None:
        tag = hashlib.sha256(SOURCE.read_bytes()).hexdigest()[:16]
        out = Path(tempfile.gettempdir()) / f"sparkbrain-endurance-{os.getuid()}-{tag}.so"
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


@dataclass
class Spark:
    number: int
    unit: int  # its place in field.c
    born_ms: float
    source: list[int]
    target: list[int]
    lag: float
    enough: int
    cue: Cue
    label: str
    right: int = 0  # touches that kept it
    fired: list[float] = field(default_factory=list)  # the last 20


class Life:
    width = 16  # of the field; it has as many places to touch
    hurry = 1  # so many times as often something comes

    def __init__(self, arm: Arm, noise_seed: int, topology_seed: int = 41) -> None:
        self.arm, self.birth = arm, BirthRule()
        p = self.physics = FieldPhysics(width=self.width)
        live = LiveField(p, noise_seed=noise_seed, topology_seed=topology_seed)
        fld, n = live.field, p.n_units
        conns = list(fld.connections.values())
        index = {(e.source_id, e.target_id): i for i, e in enumerate(conns)}
        exc = [fld.units[e.source_id].excitatory and e.weight > 0 for e in conns]
        out_idx, out_ptr, in_idx, in_ptr = [], [0], [], [0]
        for u in range(n):
            out_idx += [index[e.source_id, e.target_id] for e in fld.outgoing[u]]
            out_ptr.append(len(out_idx))
            rows = sorted((e.source_id, index[e.source_id, e.target_id]) for e in fld.incoming[u])
            in_idx += [i for _, i in rows if exc[i]]
            in_ptr.append(len(in_idx))
        r = arm.rule or UseRule()
        tau = r.tau_ms / r.forget
        rule = [r.eta, r.window_ms, r.cap, tau, r.hold, r.idle, r.input_tail_ms,
                r.idle if r.count == "all" else 0.0, r.refill, r.refill_ms]  # fmt: skip
        phys = [p.inhibition, p.homeo_eta, p.homeo_target_hz, p.homeo_period_ms, p.homeo_min,
                p.homeo_max, p.fatigue_increment, p.fatigue_tau_ms, p.noise_current,
                p.noise_rate_hz / 1000.0]  # fmt: skip
        self.n, self.m, self.t = n, len(conns), 0
        self.receptors = list(live.receptors)
        self.exc = np.array(exc)
        self.w0 = np.array([e.weight for e in conns])
        self.keys = [(e.source_id, e.target_id) for e in conns]
        self.lib = lib()
        self._rng(noise_seed)
        self.ptr = ct.c_void_p(
            self.lib.sim_new(
                n, self.m, n + SPARE, self.m + 16 * SPARE, _d(phys),
                _d([fld.units[u].base_threshold for u in range(n)]),
                _i([e.source_id for e in conns]), _i([e.target_id for e in conns]), _d(self.w0),
                _d([e.delay_ms for e in conns]), _i(out_ptr), _i(out_idx), _i(in_ptr), _i(in_idx),
                self.noise.ctypes.next_double, self.noise.ctypes.state,
                int(arm.rule is not None), _d(rule),
            )
        )  # fmt: skip
        self.lib.sim_slower(self.ptr, ct.c_double(self.birth.tau_ms / tau))
        self.lib.sim_by_hit(self.ptr, 1)
        self.sparks: list[Spark] = []  # the living, oldest first
        self.born = 0
        self.deaths: list[tuple[float, str, int]] = []  # born, label, died
        self.last_birth = -1e9
        self.touched: list[tuple[int, int]] = []
        self.felt: list[tuple[float, int]] = []
        self.counts = np.zeros(n)  # spikes of each unit of the field since it was last read
        self.window = self.top = 0.0  # spikes of the field in this window; the most in one

    def _rng(self, seed: int) -> None:
        self.noise = np.random.default_rng(seed).bit_generator

    def __del__(self) -> None:
        if getattr(self, "ptr", None):
            self.lib.sim_free(self.ptr)
            self.ptr = None

    def copy(self, noise_seed: int, *, learns: bool) -> Life:
        """Another life that goes on from this moment, with other noise."""
        twin = object.__new__(type(self))
        twin.__dict__.update({k: v for k, v in self.__dict__.items() if k != "ptr"})
        for k in ("sparks", "deaths", "touched", "felt", "counts"):
            setattr(twin, k, copy.deepcopy(getattr(self, k)) if k != "deaths" else [])
        twin.ptr = ct.c_void_p(self.lib.sim_clone(self.ptr))
        twin._rng(noise_seed)
        self.lib.sim_noise(twin.ptr, twin.noise.ctypes.next_double, twin.noise.ctypes.state)
        if not learns:
            self.lib.sim_learn(twin.ptr, 0)
        return twin

    # -- time ------------------------------------------------------------------

    def run(self, ms: int, *, every: bool = False) -> list[tuple[float, int]]:
        """``every``: return all spikes (else only those of Sparks, for their own use)."""
        end, got = self.t + ms, []
        while self.t < end:
            step = min(end - self.t, WINDOW - self.t % WINDOW)
            room = 400 * step + 1000 if every else 20_000
            t, u = np.empty(room), np.empty(room, np.int32)
            before = self.counts.sum()
            args = (room, _d(t), _i(u), _d(self.counts), int(every), ct.c_double(0.0))
            k = self.lib.sim_run(self.ptr, step, *args)
            if k < 0:
                raise RuntimeError("too many spikes")
            self.t += step
            self.window += self.counts.sum() - before
            if self.t % WINDOW == 0:
                self.top = max(self.top, self.window)
                self.window = 0.0
            spikes = list(zip(t[:k].tolist(), u[:k].tolist(), strict=True))
            if self.sparks and k:
                its = {s.unit: s for s in self.sparks}
                for a, x in spikes:
                    if x >= self.n:
                        its[x].fired = [*its[x].fired[-19:], a]
            got += spikes
            if self.t % 1000 == 0 and self.sparks:
                self._reap()
        return got

    def _reap(self) -> None:
        w, _, src = self.links()
        least = self.birth.die * self.birth.push
        for s in list(self.sparks):
            if w[src == s.unit].max(initial=0.0) < least:
                self.lib.sim_death(self.ptr, s.unit)
                self.sparks.remove(s)
                self.deaths.append((s.born_ms, s.label, self.t))

    def links(self) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Weight, use and source of every link; those of the field are the first ``m``."""
        return self.state()[:3]

    def state(self) -> tuple[np.ndarray, ...]:
        m, n = self.m + 16 * SPARE, self.n + SPARE
        w, use, base = np.empty(m), np.empty(m), np.empty(n)
        src, dst, alive = np.empty(m, np.int32), np.empty(m, np.int32), np.empty(n, np.int8)
        args = [a.ctypes.data_as(ct.c_void_p) for a in (w, use, base, src, dst, alive)]
        self.lib.sim_get(self.ptr, *args)
        return w, use, src, dst, base[: self.n]

    # -- touches (birth.py) ------------------------------------------------------

    def pair(self, what: Pair, label: str = "") -> None:
        """The runtime's ``pair``: both touches are put in at once. Returns 2 ms after the
        second one."""
        self.inject([(0.0, r, CURRENT) for r in what[0]] + [(GAP, r, CURRENT) for r in what[1]])
        self._meet(what[0], label + ":cue")
        self.run(GAP - 2)
        self._meet(what[1], label)

    def inject(self, schedule: list[tuple[float, int, float]]) -> None:
        """Only the input; Sparks learn nothing from it (``pair`` sees to that)."""
        off, units, cur = zip(*((t, self.receptors[r], c) for t, r, c in schedule), strict=True)
        self.lib.sim_inject(self.ptr, len(off), _d(off), _i(units), _d(cur))

    def _meet(self, places: tuple[int, ...], label: str) -> None:
        """A touch that comes at this moment. Returns after 2 ms."""
        now, units = self.t, [self.receptors[p] for p in places]
        its = said = None
        if self.arm.birth:
            self.touched = [x for x in self.touched if x[0] > now - 100]
            before = sorted({u for t, u in self.touched if 8 <= now - t <= 40})
            self.touched += [(now, u) for u in units]
            its = self._whose(before, sorted(units))
            said, kept = self._surprise(now, units, its)
        self.run(2)
        if not self.arm.birth:
            return
        last = np.empty(self.n)
        self.lib.sim_last(self.ptr, _d(last))
        self.felt = [x for x in self.felt if x[0] > now - 100]
        self.felt += [(float(last[u]), u) for u in units if last[u] >= now]
        early = {u: at for at, u in self.felt if now - 40 <= at <= now - 8}
        if len(early) < 2:
            return
        if its is not None:
            if its in self.sparks:
                self._learn_cue(its, now, early)
        elif said > self.birth.line and now - self.last_birth >= self.birth.wait_ms:
            self._bear(now, units, early, before, kept, label)

    def _whose(self, before: list[int], now: list[int]) -> Spark | None:
        """The Spark whose stimulus this is."""
        return next((s for s in self.sparks if (s.cue.before, s.cue.now) == (before, now)), None)

    def _surprise(self, now: int, units: list[int], its: Spark | None) -> tuple[float, bool]:
        r, said, those = self.birth, set(), []
        firing = [s for s in self.sparks if s.fired and s.fired[-1] > now - 60
                  and any(abs(at + s.lag - now) <= 8 for at in s.fired)]  # fmt: skip
        if firing:
            w, _, src, dst, _ = self.state()
            for s in firing:
                mine = np.nonzero(src == s.unit)[0]
                weight = dict(zip(dst[mine].tolist(), w[mine].tolist(), strict=True))
                right = [u for u in s.target if u in units and weight[u] >= r.known * r.push]
                said.update(right)
                if 2 * len(right) > len(s.target):
                    those.append((s, right))
        return 1.0 - len(said) / len(units), self._keep(its, those)

    def _keep(self, its: Spark | None, those: list[tuple[Spark, list[int]]]) -> bool:
        if its is not None:
            those = [(its, its.target)]
        elif those:
            those = [max(those, key=lambda x: (len(x[1]), -len(x[0].target), -x[0].born_ms))]
        for s, right in those:
            self.lib.sim_hit(self.ptr, s.unit, len(right), _i(right))
            s.right += 1
        return bool(those)

    def _learn_cue(self, s: Spark, now: int, early: dict[int, float]) -> None:
        r = self.birth
        s.cue.add({u: now - at for u, at in early.items()})
        comings = sum(s.cue.sizes)
        usual = [(int(u), lead) for u, n, lead in s.cue.count if n >= r.least * comings]
        if not usual:
            return
        near = min(lead for _, lead in usual)
        s.source = [u for u, _ in usual]
        s.enough = min(len(usual), s.cue.fired(r.poor))
        s.lag = min(max(near - 4.0, 2.5), 22.0)
        push = [r.reach * r.threshold / s.enough] * len(usual)
        delay = [3.0 + lead - near for _, lead in usual]
        args = (len(usual), _i(s.source), _d(push), _d(delay), ct.c_double(s.lag))
        if self.lib.sim_rewire(self.ptr, s.unit, *args) < 0:
            raise RuntimeError("no room for links")

    def _bear(self, now: int, units: list[int], early: dict[int, float], before: list[int],
              kept: bool, label: str) -> None:  # fmt: skip
        r = self.birth
        same = [s for s in self.sparks if _same(s.source, early) and _same(s.target, units)]
        if same and not kept:
            self._keep(None, [(s, [u for u in s.target if u in units]) for s in same])
        if same or len(self.sparks) >= r.room:
            return
        last = max(early.values())
        cue = Cue(list(before or sorted(early)), sorted(units))
        cue.add({u: now - at for u, at in early.items()})
        lag = min(max(now - (last + 4.0), 2.5), 22.0)
        k, o = len(early), len(units)
        unit = self.lib.sim_birth(
            self.ptr, ct.c_double(r.threshold), ct.c_double(r.fade_ms), 0, 1,
            k, _i(list(early)), _d([r.reach * r.threshold / k] * k),
            _d([3.0 + last - at for at in early.values()]),
            o, _i(units), _d([r.push] * o), _d([lag] * o),
        )  # fmt: skip
        if unit < 0:
            raise RuntimeError("no room for a Spark")
        self.born += 1
        self.last_birth = now + 2.0
        self.sparks.append(
            Spark(self.born, unit, now + 2.0, list(early), list(units), lag, k, cue, label)
        )
