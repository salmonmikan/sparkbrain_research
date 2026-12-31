"""Units that fire when two stimuli came one after the other, recruited while the field is taught.

``teach`` is base.teach, and at every moment something comes in at most ``wait_ms`` after
something else came in:

  recruit  if no unit of any set recruited earlier fired, ``size`` units with no job yet (never
           fired by a stimulus so far, drawn by lot) become a set, provided both stimuli were felt
           (``awake``). They lose every connection they had and get one from each receptor poked
           now and one from each poked before, the older ones slower by as much time as passed in
           between, so that both arrive together. One half alone seldom fires them.
  pass on  the set that fired most at the last moment (``rings`` units or more) gets connections
           from all its units to the receptors poked now and to the units that hear at least two
           of them, slow enough to arrive when that stimulus is due again.

``kind="now"``: the ears hear only what is poked now, twice as strongly, so that they cannot tell
what came before. From then on these connections learn, fade and share the target's cap like any
other new one. The program does the recruiting; it uses firing and its times, not the names of
places or orders. ``kind="none"`` is base.teach, number for number (test_pairs.py), and
``kind="placed"`` the same with cells that someone who knows the orders put in beforehand (the rows
of given.wires): nothing is recruited, but they too learn, fade and share.
"""

from __future__ import annotations

import ctypes as ct
from dataclasses import dataclass, field, replace
from typing import Any

import base  # first: it puts the shared code on the path

# isort: split
import fast
import grow
import nerve
import numpy as np
import order
import split


@dataclass(frozen=True)
class Pairs:
    kind: str = "pair"
    size: int = 8
    ear: float = 0.3
    out: float = 1.0
    wait_ms: int = 60
    near_ms: float = 3.0
    hear_ms: int = 10
    awake: int = 2  # so many receptors must have fired, both times, to recruit
    rings: int = 3  # a set passes on if so many of its units fired


CODE = """
void sim_empty(Sim *s, int u) { /* the unit loses all connections and grows none by itself */
    for (int e = 0; e < s->m; e++) {
        if (s->dst[e] == u) s->spent[e] = 1;
        if (s->src[e] == u || s->dst[e] == u) s->w[e] = s->w0[e] = 0;
    }
    s->births[u] = s->most; s->budget[u] = 0;
}
int sim_tie(Sim *s, int from, int to, double w, double delay, int room) {
    int e = s->pair[from * s->n + to];
    if (e < s->old || s->w0[e] > 0) return -1; /* none where a first connection was: ~1% */
    s->w[e] = s->w0[e] = w; s->delay[e] = delay; s->spent[e] = 1;
    if (room) s->budget[to] += w; /* an ear's cap is what it starts with */
    return e - s->old;
}
"""


def install() -> None:
    edits = [(o, n.replace(nerve.TELL, nerve.TELL + CODE)) for o, n in nerve._edits()]
    if sum(CODE in n for _, n in edits) != 1:
        raise RuntimeError("nerve.py changed, no single place for the new functions")
    split.install(edits, "pairs")
    fast._lib.grows = fast._lib.causes = fast._lib.nerves = True


@dataclass
class Sets:
    """What the program keeps while teaching."""

    live: Any
    ref: Any
    rule: Pairs
    seed: int
    sets: list[np.ndarray] = field(default_factory=list)
    before: Any = None  # when something last came in, the receptors that fired, those poked
    rang: Any = None  # the set that fired most then
    whence: list[tuple[int, int]] = field(default_factory=list)  # per set, a receptor before, now

    def __post_init__(self) -> None:
        n, ref = base.PHYSICS.n_units, self.ref
        self.draw = np.random.default_rng(5_000_000 + self.seed)
        self.lines = np.zeros((n, n), bool)  # receptor -> unit, there from the start
        up = (ref.w > 0) & (ref.src < base.two.WIDTH)
        self.lines[ref.src[up], ref.dst[up]] = True
        self.sends = np.zeros(n, bool)
        self.sends[ref.src[ref.w > 0]] = True
        self.free = self.sends & (np.arange(n) >= base.two.WIDTH)

    def tie(self, a: int, b: int, w: float, delay: float, ear: bool = False) -> None:
        lib, d = self.live.lib, ct.c_double
        k = lib.sim_tie(self.live.ptr, int(a), int(b), d(w), d(delay), int(ear))
        if k >= 0:
            self.live.new_delay[k] = delay

    def place(self, rows: np.ndarray) -> None:
        """Sets of ``size`` with all their connections, (source, target, weight, delay)."""
        ears = rows[rows[:, 0] < base.two.WIDTH]
        _, first = np.unique(ears[:, 1], return_index=True)
        cells = ears[np.sort(first), 1].astype(int).reshape(-1, self.rule.size)
        for units in cells:
            self.sets.append(units)
            mine = ears[ears[:, 1] == units[0]]
            slow = mine[np.argsort(-mine[:, 3], kind="stable")]
            self.whence.append((int(slow[0, 0]), int(slow[-1, 0])))
        for u in cells.ravel():
            self.live.lib.sim_empty(self.live.ptr, int(u))
        for a, b, w, delay in rows:
            self.tie(a, b, w, delay, a < base.two.WIDTH)

    def recruit(self, now: list[int], old: list[int], gap: int) -> None:
        r = self.rule
        units = self.draw.permutation(np.flatnonzero(self.free))[: r.size]
        if len(units) < r.size:
            return
        self.free[units] = False
        self.sets.append(units)
        self.whence.append((old[0], now[0]))
        for u in units:
            self.live.lib.sim_empty(self.live.ptr, int(u))
            for v in now:
                self.tie(v, u, r.ear * (2 if r.kind == "now" else 1), r.near_ms, True)
            for v in old if r.kind == "pair" else []:
                self.tie(v, u, r.ear, r.near_ms + gap, True)

    def reach(self, poked: list[int], fired: np.ndarray) -> np.ndarray:
        """Whom the set that fired last time passes on to."""
        reached = self.lines[poked].sum(0) >= 2
        reached[poked] = True
        return reached

    def came_in(self, t: int, poked: list[int]) -> None:
        """Called ``hear_ms`` after ``poked`` were poked at ``t``; the field has run until then."""
        fired = self.live.counts > 0
        heard = [r for r in poked if fired[r]]
        direct = fired & (self.lines[heard].sum(0) >= 2)
        direct[heard] = True
        rang = [int(fired[s].sum()) for s in self.sets]
        self.free &= ~direct
        if self.before and t - self.before[0] <= self.rule.wait_ms:
            gap = t - self.before[0]
            if self.rang is not None:
                reached = self.reach(poked, fired)
                for a in self.rang:
                    for b in np.flatnonzero(reached):
                        if a != b:
                            self.tie(a, b, self.rule.out, gap - self.rule.near_ms)
            both = min(len(heard), len(self.before[1])) >= self.rule.awake
            if both and not sum(rang):
                self.recruit(poked, self.before[2], gap)
        clear = bool(rang) and max(rang) >= self.rule.rings
        self.rang = self.sets[int(np.argmax(rang))] if clear else None
        self.before = (t, heard, poked)


def teach(
    seed: int, topology: int, taught: list[Any], rule: Pairs, placed: Any = None
) -> tuple[Any, ...]:
    """Weights of the first connections, the new ones, the recruited units, set by set, and per
    set one receptor of the stimulus before and one of the stimulus then."""
    install()
    physics = base.PHYSICS
    ref, (growth, gate) = order.Field(physics, 0, 1, topology), base.RULE
    use = order.UsePlasticity(replace(order.RULE, window_ms=growth.reach_ms))
    total = order.TRAIN_SETTLE_MS + len(taught) * order.EVERY_MS + order.REST_MS
    live = order.FastLive(physics, 1_000_000 + seed, use, total, topology)
    grow.use(live, ref.src, ref.dst, ref.w, growth, seed, physics.width)
    nerve.use(live, gate, seed)
    live.run(order.TRAIN_SETTLE_MS)
    sets = Sets(live, ref, rule, seed)
    if rule.kind == "placed":
        sets.place(placed)
    for pokes in taught:
        live.inject(pokes)
        start = live.t
        if rule.kind in ("pair", "now"):
            for at in sorted({p[0] for p in pokes}):
                lead = min(int(at), 1)  # a poke at ms 40 fires in the step that ends then
                live.run(start + int(at) - lead - live.t)
                live.run(rule.hear_ms + lead)
                sets.came_in(start + int(at), [p[1] for p in pokes if p[0] == at])
        live.run(start + order.EVERY_MS - live.t)
    live.run(order.REST_MS)
    ends = zip(ref.src, ref.dst, ref.w, strict=True)
    keys = sorted((int(s), int(t)) for s, t, w in ends if w > 0)
    learned = dict(zip(keys, live._get()[0][: len(keys)], strict=True))
    cells = np.array(sets.sets, int).reshape(-1, rule.size)
    return learned, grow.born(live), cells, np.array(sets.whence, int).reshape(-1, 2)


def reader(seed: int, topology: int, learned: Any, new: Any, cells: Any, branches: int) -> Any:
    """base.Reader, in which the recruited units have lost their first connections too (those
    that inhibit are not among the ones that are learned)."""
    f = base.Reader(seed, topology, learned, new, branches)
    x, first = f.field, np.arange(len(f.field.w)) < 0
    grown = {(int(s), int(t)) for s, t in new[:, :2]}
    for i in np.flatnonzero(np.isin(x.src, cells) | np.isin(x.dst, cells)):
        first[i] = (int(x.src[i]), int(x.dst[i])) not in grown
    x.w = np.where(first, 0.0, x.w)
    order.lib().sim_weights(x.ptr, order._d(x.w))
    return f
