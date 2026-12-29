"""One continuous life of the field per (seed, history, arm). Learning is never paused.

    settle 3 s -> events every 500 ms -> no input for up to 30 s

At the end of the settling and at each check after the last event the wiring is written
down and a *copy* of the field (learning frozen in the copy) is probed, so looking never
disturbs the life itself.

Two kinds of history:
  "forward" / "backward"  ``n`` strokes of one direction (what is the core of the stroke?)
  "left" / "right"        20 pokes, 18 at the named end of the receptor row and 2 at the
                          other, in a random order (does the frequent one stay more?)
"""

from __future__ import annotations

import math
import sys
from functools import cache
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
for p in (ROOT / "src", HERE):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from fast import FastLive  # noqa: E402
from shapes import Shape  # noqa: E402

from sparkbrain.runtime import FieldPhysics, poke, stroke  # noqa: E402

SETTLE_MS = 3000
STROKE_MS = 96
EVERY_MS = 500
CHECK_MS = (300, 1000, 3000, 10_000, 30_000)
PROBE_MS = 100
CENTER = (6, 7, 8, 9)
PLACES = {"left": (1, 2, 3, 4, 5), "right": (10, 11, 12, 13, 14)}
N_POKES, N_RARE = 20, 2
OTHER = {"forward": "backward", "backward": "forward", "left": "right", "right": "left"}


def noise_seed(seed: int) -> int:
    return 5000 + seed


def spots(shape: Shape | None) -> dict[str, tuple[int, ...]]:
    """Where the two places are; in a field of another width, the same parts of the row."""
    return PLACES if shape is None else {p: shape.place(p) for p in PLACES}


def _physics(shape: Shape | None, **changes: float) -> FieldPhysics:
    return FieldPhysics(**changes) if shape is None else shape.physics(**changes)


def events(
    seed: int, history: str, n: int, shape: Shape | None = None,
    at: dict[str, tuple[int, ...]] | None = None,
) -> list[Any]:  # fmt: skip
    """For the two places ``n`` counts all pokes; ``N_RARE`` of them are at the other place."""
    if history in PLACES:
        at = at or spots(shape)
        order = np.random.default_rng(90_000 + seed).permutation(n)
        rare = {int(k) for k in order[:N_RARE]}
        return [poke(at[OTHER[history] if k in rare else history]) for k in range(n)]
    return [stroke(history, width=_physics(shape).width)] * n


@cache
def place_edges(
    place: str, gain: float, topology: int = 41, shape: Shape | None = None
) -> np.ndarray:
    """Connections whose ends co-fire when a place is poked in a fresh field without noise."""
    quiet = _physics(shape, exc_gain=gain, noise_rate_hz=0.0)
    live = FastLive(quiet, 0, None, PROBE_MS, topology, shape)
    live.inject(poke(spots(shape)[place]))
    live.run(PROBE_MS)
    return live.cofired() > 0


def side_edges(
    history: str, gain: float, topology: int = 41, shape: Shape | None = None
) -> tuple[np.ndarray, np.ndarray]:
    """Connections of the often poked place and of the rarely poked one, without the shared."""
    often, rare = (place_edges(p, gain, topology, shape) for p in (history, OTHER[history]))
    return often & ~rare, rare & ~often


def blocked(history: str, block: str, gain: float, topology: int = 41) -> np.ndarray:
    """ "rare": only the rare place's. "other": all but the two places' own ones, so the ones both
    places use are in it (experiment 3; 2 of 202 on wiring 41). "unused": what neither uses."""
    if block == "unused":
        return ~(place_edges("left", gain, topology) | place_edges("right", gain, topology))
    often, rare = side_edges(history, gain, topology)
    if block == "rare":
        return rare
    if block != "other":
        raise ValueError(block)
    return ~(often | rare)


def life(
    seed: int, history: str, make_mech: Any, *, n: int = 1, gain: float = 3.0,
    checks: tuple[int, ...] = CHECK_MS, topology: int = 41, block: str | None = None,
    unfading: str | None = None, shape: Shape | None = None,
    at: dict[str, tuple[int, ...]] | None = None,
) -> dict[str, Any]:  # fmt: skip
    """``block`` (left/right histories only) stops the growth of the "rare" side's connections,
    or of all "other" ones, once the last input is over (see ``blocked``). The rest goes on.
    ``unfading`` stops the forgetting of such a choice of connections instead.
    ``shape``: a field of another size or density (not together with the two above).
    ``at``: the units poked at each place, when not just the receptors of ``spots`` (see
    ``FastLive`` for how deeper units are named). What is read out stays the same."""
    if shape is not None and (block is not None or unfading is not None):
        raise ValueError("block and unfading are only for the runtime's shape")
    todo = events(seed, history, n, shape, at)
    stroke_ms = STROKE_MS if shape is None else 6 * shape.width  # one receptor every 6 ms
    total = SETTLE_MS + EVERY_MS * len(todo) + checks[-1] + 2 * PROBE_MS
    physics = _physics(shape, exc_gain=gain)
    live = FastLive(physics, noise_seed(seed), make_mech(), total, topology, shape)
    out: dict[str, Any] = {"seed": seed, "history": history, "n": len(todo)}
    out["settle_rate_hz"] = float(live.run(SETTLE_MS).sum() / live.n / (SETTLE_MS / 1000))
    out["w_before"] = live.rel()
    if history in PLACES:
        for place in PLACES:
            out[f"edges_{place}"] = place_edges(place, gain, topology, shape)
    at0 = live.cofired()
    peak = 0.0
    for k, schedule in enumerate(todo):
        live.inject(schedule)
        trace = live.run(stroke_ms if k == len(todo) - 1 else EVERY_MS)
        peak = max(peak, float(trace[-50:].sum() / live.n / 5.0))
    out["use_train"] = live.cofired() - at0
    out["w_0"] = live.rel()
    out["use_0"] = live.used()
    ledger = live.ledger()
    if block is not None:
        live.set_idle_growth(~blocked(history, block, gain, topology))
    if unfading is not None:
        live.set_fading(~blocked(history, unfading, gain, topology))
    done, rates = 0, []
    for ms in checks:
        trace = live.run(ms - done)
        rates.append(float(trace.sum() / live.n / ((ms - done) / 1000)))
        blocks = trace[: len(trace) // 50 * 50].reshape(-1, 50).sum(axis=1)
        peak = max(peak, float(blocks.max() / live.n / 5.0))
        done = ms
        out[f"w_{ms}"] = live.rel()
        if history in PLACES:
            for place, receptors in spots(shape).items():
                out[f"resp_{place}_{ms}"] = live.probe(poke(receptors), PROBE_MS)
        else:
            if shape is None:  # response read-outs are not part of the runs on other shapes
                out[f"center_{ms}"] = live.probe(poke(CENTER), PROBE_MS)
                out[f"bwd_{ms}"] = live.probe(stroke("backward"), PROBE_MS)
    out["rates_hz"] = rates
    out["ledger"] = live.ledger() - ledger  # grown, faded, handed back since the last input
    out["last_rate_hz"] = float(trace[-1000:].sum() / live.n)
    # reverberation's runaway line: 50 ms averaging >= 0.5 spikes per unit per 10 ms
    out["peak_rate"] = peak
    return out


def cos_matrix(rows: np.ndarray) -> np.ndarray:
    norm = np.linalg.norm(rows, axis=1)
    safe = np.where(norm == 0, 1.0, norm)
    d = 1.0 - (rows / safe[:, None]) @ (rows / safe[:, None]).T
    zero = norm == 0
    d[zero[:, None] ^ zero[None, :]] = 1.0
    d[zero[:, None] & zero[None, :]] = 0.0
    return d


def pair_scores(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Cross-seed pair test of firing-and-wiring, as a seed x seed table (diagonal nan).

    a[i], b[i]: read-outs of seed i after history a and history b. Entry (i, j): is seed
    i's read-out closer to seed j's of the same history than to seed j's of the other?
    Mean of the table = pair accuracy, chance 0.5, ties count half.
    """
    n = len(a)
    d = cos_matrix(np.vstack([a, b]))
    aa, ab, ba, bb = d[:n, :n], d[:n, n:], d[n:, :n], d[n:, n:]

    def score(same: np.ndarray, diff: np.ndarray) -> np.ndarray:
        tie = np.abs(same - diff) < 1e-12
        return np.where(tie, 0.5, (same < diff).astype(float))

    s = (score(aa, ab) + score(bb, ba)) / 2
    np.fill_diagonal(s, math.nan)
    return s


def pair_accuracy(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.nanmean(pair_scores(a, b)))
