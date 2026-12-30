"""Sparks born all alike: their birth, their lives, and the lab in which their work is measured."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import numpy as np
from field import Born, Field, Net, Rule, State, net

KINDS = 48
LEFT, RIGHT = (1, 2, 3, 4, 5), (10, 11, 12, 13, 14)
SLOW = 30.0  # ms from one receptor to the next in a slow stroke; in a fast touch all at once
SETTLE_MS, LIVE_MS, EVERY_MS = 3000, 120_000, 500
WORLDS = ("X", "Y")  # X: left touched fast, right slowly. Y: the other way round
MEETINGS = ("apart", "together")  # both fast: left and right in turn; both at once, then a pause
FROZEN = Rule(wire=False, threshold=False)
STIMULI: tuple[tuple[tuple[int, ...], float], ...] = (
    ((), 0.0), (LEFT, 0.0), (LEFT, SLOW), (RIGHT, 0.0), (RIGHT, SLOW))  # fmt: skip
GRID = np.arange(16, 128)  # the units whose answer is counted: the grid without receptors


@dataclass(frozen=True)
class Choice:
    """Partners chosen anew after birth. After every ``every`` touches each Spark lets ``drop_in``
    of its inputs and ``drop_out`` of its outputs go and tries as many others, drawn by lot from
    those it could have, at the strength all are born with. It lets those go that had least to do
    with its own firing since the last time: inputs that seldom fired in the 20 ms before it,
    outputs that seldom fired in the 20 ms after it (before it, if it holds down). ``by_lot``: as
    many, at the same moments, but which ones is drawn by lot. ``room``: how many Sparks one unit
    can have as listeners; a full one takes no new ones (0: no limit)."""

    drop_in: int = 2
    drop_out: int = 0
    every: int = 20
    window: float = 20.0
    by_lot: bool = False
    room: int = 0


@lru_cache(maxsize=4)
def wiring(topology: int, fixed_in: bool = False, reach: tuple[int, int] = (0, 0)) -> Net:
    """The grid with 48 Sparks. Each sits at a place drawn by lot, listens to 12 of the 18 nearest
    exciting units and reaches 6 of the 14 nearest others. ``fixed_in``: the inputs keep the
    strength they are born with. ``reach``: how many of the nearest units a Spark could have as
    inputs and as outputs; those it is not born with start at weight 0."""
    w = net(topology)
    rng = np.random.default_rng([topology, 3])
    xy = np.array([(u % 16, u // 16) for u in range(128)], float)
    sources, targets, more_s, more_t = [], [], [], []
    for _ in range(KINDS):
        near = np.argsort(np.hypot(*(xy - rng.uniform((0, 0), (15, 7))).T), kind="stable")
        s = rng.choice([u for u in near if w.excit[u]][:18], 12, replace=False)
        t = rng.choice([u for u in near if u >= 16 and u not in s][:14], 6, replace=False)
        sources.append(tuple(map(int, s)))
        targets.append(tuple(map(int, t)))
        could_s = [int(u) for u in near if w.excit[u]][: reach[0]]
        could_t = [int(u) for u in near if u >= 16][: reach[1]]
        more_s.append(tuple(u for u in could_s if u not in s))
        more_t.append(tuple(u for u in could_t if u not in t))
    total = np.median([w.w[w.in_idx[w.in_ptr[u] : w.in_ptr[u + 1]]].sum() for u in GRID])
    return net(topology, 3.0, Born(tuple(sources), tuple(targets), float(total / 12), 1.0,
                                   fixed_in=fixed_in, more_sources=tuple(more_s),
                                   more_targets=tuple(more_t)))  # fmt: skip


def live(w: Net, seed: int, world: str, rule: Rule, start: float,
         given: np.ndarray | None = None,
         holds: np.ndarray | None = None,
         choice: Choice | None = None, lot: Any = 0,
         touches: Any = None, steps: Any = None, keep: Any = ()) -> dict[str, Any]:  # fmt: skip
    """120 s with a touch every 500 ms, left and right in turn. ``start``: the side of all Sparks
    at birth. ``given`` / ``holds``: sides / hold times to be put on them before each touch, instead
    of a rule. ``choice``: partners are chosen anew; ``lot`` seeds what is drawn there.
    ``touches``: the places touched, one after the other (empty: a pause), in place of a world,
    at once or, with ``steps``, with so many ms from one receptor to the next.
    ``keep``: the states before these touches are kept as well."""
    if touches is None and world not in WORLDS + MEETINGS:
        raise ValueError(world)
    turns = LIVE_MS // EVERY_MS if touches is None else len(touches)
    f = Field(w, seed, SETTLE_MS + turns * EVERY_MS, rule)
    f.mute(w.born)  # not there yet
    f.run(SETTLE_MS)
    f.mute([])
    side = np.ones(w.n)
    side[w.born] = start
    f.side(side)
    count, peak, path, hold_path, kept = np.zeros(w.n), 0.0, [], [], []
    if choice:
        f.note_partners(choice.window)
        rng = np.random.default_rng(lot)
    for k in range(turns):
        if given is not None:
            side[w.born] = given[k]
            f.side(side)
        now = f.state()
        if holds is not None:
            now.tau[w.born] = holds[k]
            f.hold(now.tau)
        if choice and k and k % choice.every == 0:
            f.set_weights(choose(w, now, f.partners(), choice, rng))
        path.append(now.side[w.born])
        hold_path.append(now.tau[w.born])
        if k in keep:
            kept.append(f.state())
        if touches is not None:
            if touches[k]:
                f.poke(touches[k], step_ms=steps[k] if steps else 0.0)
        elif world in WORLDS:
            place, fast = (LEFT, world == "X") if k % 2 == 0 else (RIGHT, world == "Y")
            f.poke(place, step_ms=0.0 if fast else SLOW)
        elif world == "apart":
            f.poke(LEFT if k % 2 == 0 else RIGHT)
        elif k % 2 == 0:
            f.poke(LEFT + RIGHT)
        count += f.run(EVERY_MS)
        peak = max(peak, float(f.trace[-50:].sum() / w.n / 5.0))
    rate = count / (turns * EVERY_MS / 1000)
    return {"state": f.state(), "kept": kept, "path": np.array(path), "peak": peak,
            "hold_path": np.array(hold_path),
            "rate_grid": float(rate[:128].mean()),
            "rate_born": float(rate[128:].mean())}  # fmt: skip


def choose(w: Net, now: State, near: tuple[np.ndarray, np.ndarray], c: Choice,
           rng: np.random.Generator) -> np.ndarray:  # fmt: skip
    """The weights after every Spark let some partners go and took others."""
    out, (before, after) = now.w.copy(), near
    into = np.isin(w.dst, w.born)
    for u in rng.permutation(w.born) if c.room else w.born:
        ins, outs = np.nonzero(w.dst == u)[0], np.nonzero(w.src == u)[0]
        agree = np.sign(now.side[u]) * (before - after)
        for mine, partner, others, score, drop in (
            (ins, w.src, w.dst[outs[now.w[outs] != 0]], before, c.drop_in),
            (outs, w.dst, w.src[ins[now.w[ins] != 0]], agree, c.drop_out)):  # fmt: skip
            have = mine[out[mine] != 0]
            free = mine[(out[mine] == 0) & ~np.isin(partner[mine], others)]
            if c.room and mine is ins:
                heard = np.bincount(w.src[into & (out != 0)], minlength=w.n)
                free = free[heard[partner[free]] < c.room]
            drop = min(drop, len(free))
            if not drop:
                continue
            lots = rng.random(len(have))
            order = np.lexsort((lots, np.zeros(len(have)) if c.by_lot else score[have]))
            gone, new = have[order[:drop]], rng.choice(free, drop, replace=False)
            out[new], out[gone] = out[gone], 0.0
    return out


def _labs(w: Net, state: State, seeds: Any) -> Any:
    for seed in seeds:
        f = Field(w, seed, 600, FROZEN)
        f.load(state)
        f.run(200)
        yield f


def answers(w: Net, state: State, seeds: Any, silent: Any = (),
            stimuli: Any = STIMULI) -> np.ndarray:  # fmt: skip
    """Seeds x stimuli x 12 bins of 20 ms x units, all states under the same noise."""
    out = []
    for f in _labs(w, state, seeds):
        f.mute(silent)
        rows = []
        for place, step in stimuli:
            c = f.clone()
            if place:
                c.poke(place, step_ms=step)
            rows.append([c.run(20) for _ in range(12)])
        out.append(rows)
    return np.array(out)


def work(w: Net, state: State, seeds: Any, touches: Any = (LEFT, RIGHT)) -> np.ndarray:
    """Sparks x 2, what one Spark does to the grid, in spikes: the change in the next 30 ms by one
    extra spike of it at rest; and what it adds (> 0) to the answer in the 60 ms after a fast
    touch, or holds down (< 0): the same touch with this one Spark silent (left and right)."""
    total = np.zeros((len(w.born), 2))
    for f in _labs(w, state, seeds):
        rest = f.clone().run(30)[GRID].sum()
        for i, u in enumerate(w.born):
            c = f.clone()
            c.kick(int(u))
            total[i, 0] += c.run(30)[GRID].sum() - rest
        for place in touches:
            touched = f.clone()  # each touch on its own: a poke waits in the field it was given to
            touched.poke(place)
            full = touched.clone().run(60)[GRID].sum()
            for i, u in enumerate(w.born):
                c = touched.clone()
                c.mute([u])
                total[i, 1] += (full - c.run(60)[GRID].sum()) / len(touches)
    return total / len(seeds)


def moved(a: np.ndarray, b: np.ndarray, units: Any) -> tuple[float, float]:
    """How far the mean answer moves from state a to state b, and how large it is in a: mean
    squares over touches, three stretches and units. Each is a product of two halves of the lab
    seeds, so chance differences do not add up: no real change gives 0 on average."""
    def halves(x: np.ndarray) -> list[np.ndarray]:
        y = x[:, 1:] - x[:, :1]
        y = np.stack([y[:, :, p:q].sum(2) for p, q in ((0, 3), (3, 6), (6, 12))], 2)[..., units]
        return [y[::2].mean(0), y[1::2].mean(0)]

    (a1, a2), (b1, b2) = halves(a), halves(b)
    return float(((b1 - a1) * (b2 - a2)).mean()), float((a1 * a2).mean())


def told_apart(x: np.ndarray, units: Any = GRID) -> float:
    """How often the four touches are told apart from one answer of the units (chance 1/4): nearest
    mean of the other lab seeds, on square roots of the counts in 0-60, 60-120, 120-240 ms."""
    v = x[:, 1:][..., units]
    v = np.sqrt(np.concatenate([v[:, :, a:b].sum(2) for a, b in ((0, 3), (3, 6), (6, 12))], -1))
    hits = 0
    for i in range(len(v)):
        means = np.delete(v, i, 0).mean(0)
        hits += sum(int(np.argmin(((v[i, k] - means) ** 2).sum(1)) == k) for k in range(4))
    return hits / 4 / len(v)
