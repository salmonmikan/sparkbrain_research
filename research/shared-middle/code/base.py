"""Teaching and reading two orders that pass through one middle place.

Teaching is experiment 13 of assembly-chain (rule ``two``: new connections grow only right after
the signal "something came in", at units reached by two receptors at once) with the task of
experiment 9: A -> M -> B and C -> M -> D ("shared"), or C -> N -> D ("separate"). New here:

- pokes of more than one place (``AM``: A, then M 40 ms later, as while teaching),
- units that are silenced while reading: every connection into and out of them is cut,
- the firing of every unit, not only which Assembly came on.
"""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "research/assembly-chain/code"))

import amount  # noqa: E402, F401
import assembly as asm  # noqa: E402
import felt  # noqa: E402
import grow  # noqa: E402
import nerve  # noqa: E402
import order  # noqa: E402
import relay  # noqa: E402
import two  # noqa: E402

GAP = relay.GAP_MS
PHYSICS = order.FieldPhysics(inhibition=two.INHIBITION, width=two.WIDTH)
RULE = felt.RULES["two"]
RUN_MS = 160


def orders(task: str, pair: str) -> list[tuple[str, ...]]:
    return two.orders(task, pair)


def stroke(places: str, at: dict[str, int], gap: int = GAP) -> list[tuple[float, int, float]]:
    """``AM``: poke A, and M ``gap`` ms later. ``-`` leaves a turn out."""
    return [
        (float(i * gap), r, c)
        for i, p in enumerate(places)
        if p != "-"
        for _, r, c in order.poke(range(at[p], at[p] + two.SIZE))
    ]


def turns(seed: int, kinds: int = 2, cycles: int = two.CYCLES) -> np.ndarray:
    """Which order comes when; for two orders the same draw as two.cycles."""
    draw = np.random.default_rng(4_000_000 + seed)
    return draw.permutation(list(range(kinds)) * cycles)


def teach(
    seed: int, topology: int, taught: list[Any], growth: Any = RULE[0], gate: Any = RULE[1]
) -> tuple[Any, np.ndarray]:
    """Weights of the first connections, and the new ones (source, target, weight, delay)."""
    nerve.install()
    ref, lives = order.Field(PHYSICS, 0, 1, topology), []

    def prepare(live: Any) -> None:
        grow.use(live, ref.src, ref.dst, ref.w, growth, seed, PHYSICS.width)
        nerve.use(live, gate, seed)
        lives.append(live)

    rule = replace(order.RULE, window_ms=growth.reach_ms)
    learned = order.train(seed, topology, taught, PHYSICS, rule, prepare)
    return learned, grow.born(lives[0])


class Reader:
    """The taught field with learning off, continued many times from the same moments."""

    def __init__(
        self, seed: int, topology: int, learned: Any, new: Any, branches: int, run_ms: int = RUN_MS
    ) -> None:
        self.branches, self.run_ms = branches, run_ms
        total = order.WARM_MS + branches * order.BETWEEN_MS + run_ms
        f = self.field = order.Field(PHYSICS, seed, total, topology, new)
        if learned is not None:
            ends = zip(f.src, f.dst, f.w, strict=True)
            f.w = np.array([learned.get((int(s), int(t)), x) for s, t, x in ends])
            order.lib().sim_weights(f.ptr, order._d(f.w))
        f.run(order.WARM_MS)

    def without(self, units: np.ndarray) -> np.ndarray:
        """Every connection but those into and out of these units."""
        return ~(np.isin(self.field.src, units) | np.isin(self.field.dst, units))

    def no_new(self, new: np.ndarray, a: np.ndarray, b: np.ndarray) -> np.ndarray:
        """Every connection but the new ones from units ``a`` to units ``b``."""
        grown = {(int(s), int(t)) for s, t in new[:, :2]}
        f = self.field
        hit = np.flatnonzero(np.isin(f.src, a) & np.isin(f.dst, b))
        keep = np.ones(len(f.src), bool)
        keep[[i for i in hit if (int(f.src[i]), int(f.dst[i])) in grown]] = False
        return keep

    def read(self, todo: list[tuple[Any, Any]]) -> list[list[tuple[np.ndarray, np.ndarray]]]:
        """``todo``: (poke, connections kept or None). Per branch and entry, spike ms and units."""
        f, out = self.field, []
        for _ in range(self.branches):
            row = []
            for poke, keep in todo:
                b = f.branch()
                if keep is not None:
                    b.cut(keep)
                if poke:
                    b.inject(poke)
                t, u = b.run(self.run_ms)
                row.append((t - f.t, u))
            out.append(row)
            f.run(order.BETWEEN_MS)
        return out


def onsets(t: np.ndarray, u: np.ndarray, groups: list[np.ndarray], run_ms: int) -> np.ndarray:
    """(Assembly, ms) onsets."""
    m, a = asm.onsets(asm.ms_raster(t, u, run_ms, PHYSICS.n_units), groups)
    on = np.zeros((len(groups), run_ms), bool)
    on[a, m] = True
    return on


def zone(first: int) -> np.ndarray:
    """All units in the columns of a place: its receptors and the seven above each."""
    cols = np.arange(first, first + two.SIZE)
    return (np.arange(PHYSICS.n_units // two.WIDTH)[:, None] * two.WIDTH + cols).ravel()


def fired(t: np.ndarray, u: np.ndarray, lo: float, hi: float) -> np.ndarray:
    x = np.zeros(PHYSICS.n_units, bool)
    x[u[(t >= lo) & (t < hi)]] = True
    return x


def record(out: Path, summary: dict[str, Any], extra: dict[str, Any]) -> None:
    order.record(out, summary, extra | {"theme": "shared-middle"})
