"""Checks for experiment 7 of early-experience: counting units one by one, and the rows."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from familiar import (  # noqa: E402
    ALIKE,
    BORN,
    LATE,
    LONG,
    NEW_LAST,
    PAUSE,
    PER_BIRTH,
    ROWS,
    TIMES,
    TURN,
    held,
    lines,
    sizes,
    wiring,
)


def test_the_rows() -> None:
    assert [r[0] * 3 == sum(r[:3]) and r[3] != r[0] for r in LATE.tolist()] == [True, True]
    assert ROWS[ALIKE].tolist() == [[0] * 4, [1] * 4] or ROWS[ALIKE].tolist() == [[1] * 4, [0] * 4]
    assert NEW_LAST.sum() == 2 and len({tuple(r) for r in ROWS.tolist()}) == len(ROWS)


def made(w, at, rng, scale=1.0):
    """Links of made-up lives: every unit leans its own way with the experience it was born for."""
    unit = w.dst[w.in_idx] - w.n_grid
    way = np.random.default_rng(3).normal(size=len(unit))
    x = np.zeros((len(ROWS), len(unit)))
    for n, worlds in enumerate(ROWS):
        for u in np.flatnonzero(at[n] >= 0):
            k = 1 + (at[n, u] - LONG) // TURN
            side = 1 if worlds[k] == 0 else -1
            x[n, unit == u] = scale * side * way[unit == u]
    return x + 0.01 * rng.normal(size=x.shape)


def test_units_count_for_the_experience_they_were_born_for() -> None:
    w, rng = wiring(41), np.random.default_rng(1)
    told = np.tile(TURN * (1 + np.arange(BORN) // PER_BIRTH), (len(ROWS), 1))
    # half of the units, in another order, some in the rest before
    other = np.full_like(told, -1)
    other[:, ::2] = LONG + TURN * rng.integers(0, 3, (len(ROWS), BORN // 2)) + PAUSE
    other[:, 0] = LONG + 1
    steady = np.array([made(w, told, rng) for _ in range(3)])
    links = np.array([made(w, other, rng, 0.5) for _ in range(3)])
    a = held(w, steady, ROWS, np.array(steady), np.array([told] * 3))
    b = held(w, steady, ROWS, links, np.array([other] * 3))
    assert a[..., 0].tolist() == [[0, 6, 6, 6]] * len(ROWS) and (a[..., 1] == a[..., 0]).all()
    assert (b[..., 0].sum(1) == BORN // 2).all() and (b[..., 1].sum(1) == BORN // 2 - 1).all()
    ratio = b[..., 2].sum() / a[..., 2].sum()
    assert 0.2 < ratio < 0.3  # half as many units, each holding half


def test_sizes_and_lines() -> None:
    v = np.zeros((1, len(ROWS), TIMES, 3))
    v[:, :, 1:] = 6, 6, 12  # steady: every unit holds 2
    late = np.zeros((1, 2, TIMES, 3))
    late[:, :, 3] = 3, 3, 4
    noticed = v.copy()
    noticed[:, ALIKE, 3] = 2, 2, 4
    m = sizes({"steady": v, "regular": v / 2, "noticed": noticed, "borrowed": late})
    assert np.isclose(m["held_steady"], 18) and np.isclose(m["held_regular"], 9)
    assert np.isclose(m["last_born_new_over_alike"], 3)
    assert np.isclose(m["last_held_new_noticed_minus_borrowed"], 4)
    flat = {f"{k}_{end}": float(x[0]) for k, x in m.items() for end in ("low", "high")}
    got = lines(flat)
    assert got["2_more_units_for_the_new"] and got["4_because_more_were_spent"]
    assert got["1_more_than_regular"] and not got["5b_less_than_told"]
