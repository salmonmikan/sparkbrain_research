"""Read Assemblies out of a field that never stops, from firing alone.

1. ``find``: units that rise and fall together in the spontaneous firing (10 ms bins).
   Correlation matrix -> components above the random-matrix (Marchenko-Pastur) line ->
   varimax -> every unit goes to its strongest component. Position is never used.
2. ``onsets``: an Assembly comes on when half of its units fired within the last 10 ms.
3. ``links``: B follows A when B comes on 1-50 ms after A.
"""

from __future__ import annotations

import numpy as np

BIN_MS = 10
ACTIVE_SPIKES = 3
LOADING = 0.4
MIN_UNITS = 3
ON_FRACTION = 0.5
ON_WINDOW_MS = 10
LINK_MS = 50


def ms_raster(t: np.ndarray, u: np.ndarray, total_ms: int, n: int) -> np.ndarray:
    m = np.zeros((total_ms, n), bool)
    m[np.clip(np.ceil(t).astype(int) - 1, 0, total_ms - 1), u] = True
    return m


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


def find(bins: np.ndarray) -> list[np.ndarray]:
    """``bins`` is spikes per 10 ms bin and unit. Returns disjoint groups of units."""
    x = bins[bins.sum(1) >= ACTIVE_SPIKES].astype(float)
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


def pair_agreement(a: list[np.ndarray], b: list[np.ndarray], n: int) -> float:
    """Of the unit pairs grouped together in either result, the share grouped in both."""

    def together(groups: list[np.ndarray]) -> np.ndarray:
        m = np.zeros((n, n), bool)
        for g in groups:
            m[np.ix_(g, g)] = True
        return m[np.triu_indices(n, 1)]

    x, y = together(a), together(b)
    return float((x & y).sum() / max(1, (x | y).sum()))


def onsets(raster: np.ndarray, groups: list[np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """(ms, Assembly) of every onset, in time order. Off for 10 ms before it can come on again."""
    w = ON_WINDOW_MS
    c = np.cumsum(np.vstack([np.zeros((w, raster.shape[1]), np.int32), raster]), 0)
    recent = np.vstack([c[w:] - c[:-w]]) > 0
    on = np.stack([recent[:, g].sum(1) >= ON_FRACTION * len(g) for g in groups], 1)
    d = np.cumsum(np.vstack([np.zeros((w + 1, on.shape[1]), np.int32), on]), 0)
    before = (d[w:-1] - d[: -w - 1]) > 0
    m, a = np.nonzero(on & ~before)
    return m, a


def link_counts(trial: np.ndarray, ms: np.ndarray, a: np.ndarray, k: int, n: int) -> np.ndarray:
    """(n trials, k, k) counts of A->B. Events must be sorted by trial, then time."""
    out = np.zeros((n, k, k), np.int32)
    for lag in range(1, len(ms)):
        same = (trial[lag:] == trial[:-lag]) & (ms[lag:] - ms[:-lag] <= LINK_MS)
        if not same.any():
            break
        ok = same & (ms[lag:] > ms[:-lag]) & (a[lag:] != a[:-lag])
        np.add.at(out, (trial[lag:][ok], a[:-lag][ok], a[lag:][ok]), 1)
    return out


def known_links(counts: np.ndarray) -> np.ndarray:
    """Links seen at least 1.5 times as often as the two Assemblies' own rates give."""
    exp = counts.sum(1, keepdims=True) * counts.sum(0, keepdims=True) / max(1, counts.sum())
    return (counts + 1) / (exp + 1) > 1.5
