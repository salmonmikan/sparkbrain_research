"""Checks for experiment 8 of early-experience: the seats, whose experience a seat holds, sizes."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import seats  # noqa: E402
from seats import (  # noqa: E402
    ARM_NAMES,
    FRESH,
    LONG,
    RARE,
    ROWS,
    SEATS,
    SHORT,
    TIMES,
    TURN,
    Life,
    earned,
    held,
    lines,
    sizes,
    wiring,
)


def test_the_rows() -> None:
    assert ROWS[0].tolist() == RARE and (ROWS[:3] + ROWS[3:] == 1).all()
    assert (ROWS[[0, 3], :3] == FRESH).all()  # one past until the rare experience is over
    for topology in range(41, 51):
        at = earned(topology, TIMES)
        turn = 1 + (at - LONG) // TURN
        assert np.bincount(turn, minlength=TIMES).tolist() == [0, 6, 6, 6, 6, 6]
        assert (earned(topology, 3) == at[:SEATS]).all()


def test_a_full_field_gives_away_the_oldest_seat(monkeypatch: Any) -> None:
    monkeypatch.setattr(seats, "TURN", 2)
    f = Life(wiring(41), 1, 1, np.zeros(0, dtype=int), 41)
    w, news = f.w, []
    for n in range(SEATS + 2):
        f.now = n
        f.birth()
        news.append(f.births[-1][1])
        unit = w.n_grid + news[-1]
        s = f.f.state()
        mine = (w.dst == unit) & (w.src < w.n_grid)
        assert np.allclose(s.w[mine], w.w[mine]) and (f.f.use()[mine] == 0).all()
        s.w[mine] *= 0.5  # it lives; the next unit in this seat starts from the beginning
        f.f.load(s)
    assert sorted(news[:SEATS]) == list(range(SEATS)) and news[SEATS:] == news[:2]
    twin = f.twin()
    twin.birth()
    assert len(f.births) == SEATS + 2 and len(twin.births) == SEATS + 3


def test_a_seat_holds_the_experience_of_its_last_unit() -> None:
    unit = np.repeat(np.arange(SEATS), 2)
    way = np.ones(len(unit))
    births = np.full((1, 1, 20, 2), -1)
    # seat 0 in the second experience and again in the last, seat 1 in the third
    births[0, 0, :3] = [[LONG, 0], [LONG + TURN, 1], [LONG + 4 * TURN, 0]]
    links = np.zeros((1, 1, len(unit)))
    links[0, 0, unit == 0], links[0, 0, unit == 1] = 0.5, -0.5
    got = held(unit, way[None], np.array([RARE]), links, births)[0]
    assert got[:, 0].tolist() == [0, 1, 1, 0, 0, 1] and got[:, 1].tolist() == [0, 0, 1, 0, 0, 1]
    assert got[:, 2].tolist() == [0, 0, 2, 0, 0, 2]  # each leans the way of its experience


def test_sizes_keep_the_draws_apart() -> None:
    rng = np.random.default_rng(1)
    m = {a: rng.random((5, len(ROWS), TIMES, 3)) for a in ARM_NAMES}
    m |= {a: rng.random((5, len(FRESH), 3, 3)) for a in SHORT}
    m["one"] = np.full(5, 0.5)
    every = sizes(m)
    assert all(v.shape == (5,) for v in every.values())
    for d in range(5):
        one = sizes({k: v[d : d + 1] for k, v in m.items()})
        assert all(np.isclose(one[k][0], every[k][d]) for k in every)
    x = m["noticed"]
    assert np.isclose(every["born_after_rare_noticed"][2], x[2, [0, 3], 3:, 0].sum(1).mean())
    assert np.isclose(every["late_held_noticed"][2], 2 * x[2, [1, 4], 5, 2].mean())
    flat = {f"{k}_{end}": 2.0 for k in every for end in ("low", "high")}
    assert list(lines(flat).values()) == [False, True, True, True, False]
