"""Read which Assemblies come on in a running field, and which one follows which.

The reading is the one of research/assembly-chain (code/assembly.py, experiment 1), here
step by step beside a run instead of afterwards:

* An Assembly is a group of units that rise and fall together while no input arrives
  (``find_groups``). It takes a minute of such firing to find them (``WATCH_MS``).
* It *comes on* when half of its units fired within 10 ms.
* B *follows* A when it comes on 1-50 ms after A. Only pairs that did so at least 1.5 times
  as often as their own rates give, while the field was watched, count as a link.

Links alone are not thinking: they are about as frequent without any input, and a wave that
just spreads to its neighbours makes them too. So the reader keeps three things to compare
with:

* **chance**: the links to expect if the moments stayed the same and only the names of the
  Assemblies were drawn by lot;
* **the same moment without the input**: when an input goes in, the field is copied and the
  copy goes on with the same coming noise but without it;
* **what the input fires by itself**: another copy in which every connection that does not
  start at the skin is cut.

``AssemblyReader`` only watches: it draws no random number and changes nothing in the field
it reads (src/sparkbrain/runtime/tests/test_assemblies.py).
"""

from __future__ import annotations

import traceback
from collections import deque
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import Future, ProcessPoolExecutor, ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .live import FieldPhysics, LiveField, Spikes, Stimulus

BIN_MS = 10
ACTIVE_SPIKES = 3
LOADING = 0.4
MIN_UNITS = 3
ON_FRACTION = 0.5
ON_WINDOW_MS = 10
LINK_MS = 50
KNOWN = 1.5

WARM_MS = 5000  # a fresh field starts with bursts; they are not watched
WATCH_MS = 60_000  # firing without input that is needed to find the Assemblies
SETTLE_MS, WINDOW_MS = 20, 200  # the chain after an input is counted 20-220 ms after its end
WAITING = 3  # inputs whose copies may be unfinished at the same time

Onset = tuple[int, int]  # (ms, Assembly)
Note = Callable[[str, float, Any], None]


# ---------------------------------------------------------------------------
# finding them


def _varimax(load: np.ndarray, iterations: int = 500) -> np.ndarray:
    p, k = load.shape
    rot, last = np.eye(k), 0.0
    for _ in range(iterations):
        a = load @ rot
        u, s, v = np.linalg.svd(load.T @ (a**3 - a * (a**2).sum(0) / p))
        rot = u @ v
        if s.sum() < last * (1 + 1e-8):
            break
        last = s.sum()
    return load @ rot


def find_groups(bins: np.ndarray) -> list[np.ndarray]:
    """``bins`` is spikes per 10 ms and unit. Units with correlated firing, as many groups as
    a random correlation matrix does not explain. Where the units lie is not used."""
    x = bins[bins.sum(1) >= ACTIVE_SPIKES].astype(float)
    if len(x) < 2:
        return []
    x -= x.mean(0)
    sd = x.std(0)
    x /= np.where(sd == 0, 1, sd)
    w, v = np.linalg.eigh(x.T @ x / len(x))
    w, v = w[::-1], v[:, ::-1]
    k = int((w > (1 + np.sqrt(x.shape[1] / len(x))) ** 2).sum())
    if k == 0:
        return []
    load = _varimax(v[:, :k] * np.sqrt(w[:k]))
    load = load * np.where(load.sum(0) < 0, -1, 1)
    owner = np.where(load.max(1) < LOADING, -1, load.argmax(1))
    groups = [np.flatnonzero(owner == j) for j in range(k)]
    return [g for g in groups if len(g) >= MIN_UNITS]


class Onsets:
    """Which Assemblies come on, 1 ms at a time. After one, an Assembly has to be off for
    10 ms before it can come on again."""

    def __init__(self, groups: Sequence[Sequence[int]], n_units: int) -> None:
        self._member = np.zeros((n_units, len(groups)))
        for j, g in enumerate(groups):
            self._member[list(g), j] = 1.0 / len(g)
        self._fired = np.full(n_units, -(10**9))
        self._was_on = np.full(len(groups), -(10**9))

    def copy(self) -> Onsets:
        twin = object.__new__(Onsets)
        twin._member = self._member
        twin._fired, twin._was_on = self._fired.copy(), self._was_on.copy()
        return twin

    def step(self, ms: int, units: Iterable[int]) -> list[int]:
        for u in units:
            self._fired[u] = ms
        recent = self._fired > ms - ON_WINDOW_MS
        on = recent @ self._member >= ON_FRACTION - 1e-9
        new = on & (self._was_on < ms - ON_WINDOW_MS)
        self._was_on[on] = ms
        return np.flatnonzero(new).tolist()


def all_onsets(groups: Sequence[Sequence[int]], raster: np.ndarray) -> list[Onset]:
    """The same for a whole (ms, units) raster at once. Beside a running field this matters:
    a thread that calls NumPy for every step waits for the field's thread every time."""

    def within(x: np.ndarray, ms: int) -> np.ndarray:  # true in one of the last ``ms`` rows
        c = np.cumsum(np.vstack([np.zeros((ms, x.shape[1]), np.int32), x]), 0, dtype=np.int32)
        return c[ms - 1 :] - np.vstack([np.zeros((1, x.shape[1]), np.int32), c[:-ms]]) > 0

    recent = within(raster, ON_WINDOW_MS)[1:]
    on = np.stack([recent[:, list(g)].mean(1) >= ON_FRACTION - 1e-9 for g in groups], 1)
    before = within(on, ON_WINDOW_MS)[:-1]
    return list(map(tuple, np.argwhere(on & ~before).tolist()))


def pairs(onsets: Sequence[Onset]) -> list[tuple[int, int]]:
    """Every (A, B) with B 1-50 ms after A, the same Assembly twice included."""
    out: list[tuple[int, int]] = []
    for i, (t, b) in enumerate(onsets):
        for s, a in reversed(onsets[:i]):
            if t - s > LINK_MS:
                break
            if s < t:
                out.append((a, b))
    return out


@dataclass(frozen=True)
class Found:
    """The Assemblies of one field, in order along the skin."""

    groups: list[list[int]]
    known: frozenset[tuple[int, int]]  # A -> B seen more often than their rates give
    seen: list[int]  # how often each came on while the field was watched
    watched_ms: int

    def to_json(self) -> dict[str, Any]:
        return {
            "groups": self.groups,
            "known": sorted(map(list, self.known)),
            "watched_ms": self.watched_ms,
        }

    def chance(self, seen: Sequence[int]) -> float:
        """How likely a pair is a known link if both names are drawn by lot."""
        p = np.asarray(seen, float) / max(1, sum(seen))
        return float(sum(p[a] * p[b] for a, b in self.known))


def find(rasters: Sequence[np.ndarray], width: int) -> Found | None:
    """``rasters`` are (ms, units) of firing without input. None if there are no two groups."""
    n = rasters[0].shape[1]
    bins = [r[: len(r) // BIN_MS * BIN_MS].reshape(-1, BIN_MS, n).sum(1) for r in rasters]
    groups = find_groups(np.concatenate(bins))
    if len(groups) < 2:
        return None
    groups.sort(key=lambda g: (float(np.mean(g % width)), int(g[0])))
    k = len(groups)
    counts, seen = np.zeros((k, k)), np.zeros(k, int)
    for r in rasters:
        came = all_onsets(groups, r)
        for a, b in pairs(came):
            if a != b:
                counts[a, b] += 1
        seen += np.bincount([a for _, a in came], minlength=k)
    expected = counts.sum(1, keepdims=True) * counts.sum(0, keepdims=True) / max(1, counts.sum())
    known = (counts + 1) / (expected + 1) > KNOWN
    np.fill_diagonal(known, False)
    return Found(
        groups=[g.tolist() for g in groups],
        known=frozenset((int(a), int(b)) for a, b in np.argwhere(known)),
        seen=seen.tolist(),
        watched_ms=sum(len(r) for r in rasters),
    )


def _alone(args: tuple[FieldPhysics, int, int, int]) -> np.ndarray:
    physics, topology_seed, seed, ms = args
    live = LiveField(physics, noise_seed=seed, topology_seed=topology_seed)
    raster = np.zeros((ms, physics.n_units), bool)
    for _ in range(WARM_MS):
        live.step()
    for i in range(ms):
        raster[i, [u for _, u in live.step()]] = True
    return raster


def watch_alone(
    physics: FieldPhysics,
    *,
    topology_seed: int = 41,
    seeds: Iterable[int] = range(500, 516),
    ms: int = 60_000,
) -> Found | None:
    """The Assemblies of a field that has not learned, from runs of their own without input.
    The defaults are the runs experiment 1 found its Assemblies in."""
    jobs = [(physics, topology_seed, s, ms) for s in seeds]
    with ProcessPoolExecutor() as pool:
        return find(list(pool.map(_alone, jobs)), physics.width)


# ---------------------------------------------------------------------------
# reading a run


@dataclass
class _Case:
    """One input: what came after it, and what the copies did."""

    t: float
    stimulus: Stimulus
    state: dict[str, Any]
    onsets: Onsets
    settled: int  # ms after the input went in: from here on the chain is counted
    end: int
    came: list[Onset] = field(default_factory=list)
    alone: bool = True  # no other input came before the end
    over: bool = False
    copies: Future[dict[str, Any]] | None = None


class AssemblyReader:
    """Watches a ``LiveField`` and tells ``note`` what it sees, as ``(kind, t_ms, value)``:

    ``"g"`` the Assemblies are known from here on: ``Found.to_json()``
    ``"a"`` Assemblies that came on in this step: ``[[assembly, [[from, ms ago], ...]], ...]``
    ``"n"`` once a second: links, links by chance, ms. Counted since the Assemblies are known,
    without the time in which an input fires the field itself
    ``"c"`` an input compared with its copies (see ``_compare``), when its window is over

    Until the Assemblies are known (``found``) it only watches. ``now=True`` finishes all
    work inside the step (for recordings); otherwise it is done in a thread of its own.
    """

    def __init__(
        self,
        live: LiveField,
        note: Note,
        *,
        found: Found | None = None,
        watch_ms: int = WATCH_MS,
        now: bool = False,
    ) -> None:
        self._live = live
        self._note = note
        self.watch_ms = watch_ms
        self._pool = None if now else ThreadPoolExecutor(1, thread_name_prefix="sparkbrain-read")
        self._raster = np.zeros((watch_ms, live.physics.n_units), bool) if not found else None
        self._row = self._watched = 0
        self._quiet_from = max(live.t, float(WARM_MS))
        self._search: Future[Found | None] | None = None
        self._cases: deque[_Case] = deque()
        self.found: Found | None = None
        self.missed = 0  # searches that found nothing, since the last that did
        self.found_at = live.t
        self._busy_until = live.t
        if found:
            self._use(found, live.t)
        live.add_observer(self._after_step)
        live.before_input.append(self._before_input)

    def close(self) -> None:
        if self._pool is not None:
            self._pool.shutdown(wait=False, cancel_futures=True)

    # -- finding -------------------------------------------------------------

    @property
    def missing_ms(self) -> float | None:
        """Field time still to be watched before the Assemblies are known; None once they are."""
        if self.found:
            return None
        if self._search is not None:
            return 0.0
        warm = max(0.0, self._quiet_from - self._live.t)
        return warm + self.watch_ms - self._watched % self.watch_ms

    @property
    def can_search(self) -> bool:
        return self._search is None and self._raster is not None and self._watched >= self.watch_ms

    def search(self) -> None:
        """Find the Assemblies (again), from the last minute of firing without input."""
        if not self.can_search or self._raster is None:
            raise ValueError("a minute of firing without input is needed first")
        raster, width = np.roll(self._raster, -self._row, 0), self._live.physics.width
        self._search = self._run(lambda: find([raster], width))

    def _run(self, work: Callable[[], Any]) -> Future[Any]:
        if self._pool is not None:
            return self._pool.submit(work)
        done: Future[Any] = Future()
        done.set_result(work())
        return done

    @staticmethod
    def _result(work: Future[Any]) -> Any:
        """None if it went wrong: a mistake in the reading must not stop the field."""
        error = work.exception()
        if error is not None:
            traceback.print_exception(error)
            return None
        return work.result()

    def _use(self, found: Found, t: float) -> None:
        self.found = found
        self.found_at = t
        self._onsets = Onsets(found.groups, self._live.physics.n_units)
        self._came: deque[Onset] = deque()
        self._seen = list(found.seen)
        self._links = self._pairs = self._ms = self._ticks = 0
        self._cases.clear()
        self._note("g", t, found.to_json())

    def _watch(self, ms: int, units: list[int]) -> None:
        if self._raster is None or ms <= self._quiet_from:
            return
        self._raster[self._row] = False
        self._raster[self._row, units] = True
        self._row = (self._row + 1) % self.watch_ms
        self._watched += 1
        if self._watched == self.watch_ms:
            self.search()
        elif self.found is None and self._watched % self.watch_ms == 0:
            self.search()  # nothing was found in the last minute: look at the next one

    # -- reading -------------------------------------------------------------

    def _before_input(self, stimulus: Stimulus) -> None:
        live = self._live
        last = int(np.ceil(stimulus.span_ms))
        self._quiet_from = max(self._quiet_from, live.t + last + SETTLE_MS + WINDOW_MS)
        self._busy_until = max(self._busy_until, live.t + last + SETTLE_MS)
        for case in self._cases:
            if not case.over:
                case.alone = False
        waiting = sum(c.copies is None or not c.copies.done() for c in self._cases)
        if not self.found or waiting >= WAITING:
            return
        case = _Case(
            live.t, stimulus, live.state_dict(), self._onsets.copy(),
            settled=last + SETTLE_MS, end=last + SETTLE_MS + WINDOW_MS,
        )  # fmt: skip
        kinds = [type(m) for m in live.mechanisms]
        case.copies = self._run(lambda: _copies(case, kinds))
        self._cases.append(case)

    def _after_step(self, t: float, spikes: Spikes) -> None:
        ms, units = round(t), [u for _, u in spikes]
        self._watch(ms, units)
        if self._search is not None and self._search.done():
            found, self._search = self._result(self._search), None
            self.missed = 0 if found else self.missed + 1
            if found:
                self._use(found, t)
        if not self.found:
            return
        known, came = self.found.known, self._came
        while came and came[0][0] < ms - LINK_MS:
            came.popleft()
        new = self._onsets.step(ms, units)
        if new:
            before = [(s, a) for s, a in came if s < ms]
            links = [[[a, ms - s] for s, a in before if (a, b) in known] for b in new]
            self._note("a", t, [[b, row] for b, row in zip(new, links, strict=True)])
            if t > self._busy_until:
                self._links += sum(map(len, links))
                self._pairs += len(before) * len(new)
            for b in new:
                self._seen[b] += 1
                came.append((ms, b))
            for case in self._cases:
                if not case.over:
                    case.came += [(ms - round(case.t), b) for b in new]
        self._ms += t > self._busy_until
        self._ticks += 1
        if self._ticks % 1000 == 0:
            chance = self._pairs * self.found.chance(self._seen)
            self._note("n", t, [self._links, round(chance, 2), self._ms])
        for case in self._cases:
            case.over = case.over or t - case.t >= case.end
        while self._cases and self._cases[0].over:
            case = self._cases[0]
            if case.copies is None or not case.copies.done():
                break
            self._cases.popleft()
            copies = self._result(case.copies)
            if copies:
                self._note("c", t, self._compare(case, copies))

    def _compare(self, case: _Case, copies: dict[str, list[Onset]]) -> dict[str, Any]:
        """``links``: [in this run, in the copy without the input], in the window after the
        input. ``direct``: what came on by the input's own firing, before that window."""
        assert self.found
        direct = {a for ms, a in copies["cut"] if ms <= case.settled}
        direct -= {a for ms, a in copies["cut_without"] if ms <= case.settled}

        def window(onsets: list[Onset]) -> list[Onset]:
            return [o for o in onsets if case.settled < o[0] <= case.end]

        both = [window(case.came), window(copies["without"])]
        return {
            "t": case.t,
            "label": case.stimulus.label,
            "window": [case.settled, case.end],
            "direct": sorted(direct),
            "links": [sum(p in self.found.known for p in pairs(o)) for o in both],
            "without": [list(o) for o in copies["without"]],
            "alone": case.alone,
        }


def _copies(case: _Case, kinds: list[Callable[[], Any]]) -> dict[str, list[Onset]]:
    """Go on from the moment before the input: without it, and with the inner field cut."""

    def go_on(cut: bool, stimulus: Stimulus | None) -> list[Onset]:
        state = case.state | ({"mechanisms": {}} if cut else {})
        live = LiveField.from_state_dict(state, mechanisms=[] if cut else [k() for k in kinds])
        if cut:
            skin = set(live.receptors)
            for edge in live.field.connections.values():
                if edge.source_id not in skin:
                    edge.weight = 0.0
        if stimulus:
            live.inject(stimulus)
        reader, start = case.onsets.copy(), round(case.t)
        came: list[Onset] = []
        for ms in range(1, (case.settled if cut else case.end) + 1):
            units = [u for _, u in live.step()]
            came += [(ms, a) for a in reader.step(start + ms, units)]
        return came

    return {
        "without": go_on(False, None),
        "cut": go_on(True, case.stimulus),
        "cut_without": go_on(True, None),
    }


__all__ = ["AssemblyReader", "Found", "Onsets", "find", "find_groups", "pairs", "watch_alone"]
