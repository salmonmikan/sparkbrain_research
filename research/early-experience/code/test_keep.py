"""Checks for experiment 9 of early-experience: the rows, who gives its seat, sizes, lines."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import keep  # noqa: E402
from keep import (  # noqa: E402
    BATCHES,
    FRESH,
    LONG,
    MAIN,
    MOST,
    PAIRS,
    PER_BIRTH,
    RARE,
    ROWS,
    RULES,
    SAME,
    SEATS,
    TIMES,
    TURN,
    YOUNG,
    Life,
    held,
    leans,
    lines,
    sizes,
    wiring,
)


def test_the_rows() -> None:
    assert ROWS[0].tolist() == RARE and (ROWS[:2] + ROWS[2:] == 1).all()
    assert (ROWS[[0, 2], : SAME + 1] == FRESH).all()
    assert (ROWS[:, :SAME] == ROWS[:, :1]).all()  # one past until the first seat is given away
    assert SAME == 1 + SEATS // PER_BIRTH and PER_BIRTH * (TIMES - 1) <= MOST
    # the places that ``roomy`` gives to the rare and the late experience have a measured leaning
    for k in (SAME, TIMES - 1):
        n = np.arange(PER_BIRTH * (k - 1), PER_BIRTH * k)
        assert set(n // SEATS * SEATS) <= set(BATCHES)


def full(rule: str) -> Life:
    """A field whose seats are taken, the units in seats 0 to 5 being older."""
    f = Life(wiring(41), 1, rule, 41, np.zeros(0, dtype=int))
    f.births = [(0, s) for s in range(SEATS)]
    f.now = 10 * TURN
    f.since[:SEATS] = np.repeat([5 * TURN, 6 * TURN], 6)
    return f


def test_who_gives_its_seat(monkeypatch: Any) -> None:
    monkeypatch.setattr(keep, "TURN", 2)
    score = np.arange(SEATS, dtype=float)[::-1]
    for rule in ("count", "idle", "least", "alike", "tag"):
        f = full(rule)
        f.rate[:SEATS], f.tag[:SEATS] = score, score
        monkeypatch.setattr(f, "uses", lambda: score)
        monkeypatch.setattr(f, "moved", lambda: score)
        monkeypatch.setattr(f, "alikeness", lambda: -score)
        assert f.seat() == SEATS - 1, rule
        f.since[SEATS - 1] = f.now - YOUNG + 1  # not judged before its first experience is over
        assert f.seat() == SEATS - 2, rule
    f = full("oldest")
    assert f.seat() < 6
    f.since[:6] = 7 * TURN
    assert f.seat() >= 6
    f = full("told")
    f.odd[:6] = True
    assert f.seat() == 6
    f = full("roomy")
    assert f.seat() == SEATS
    f = full("lot")
    f.since[:11] = f.now
    assert {f.seat() for _ in range(5)} == {11}
    f.since[:] = f.now
    f.since[3] -= 1
    assert f.seat() == 3  # all are young: the oldest


def test_a_unit_that_takes_a_seat_starts_from_the_beginning() -> None:
    f = full("oldest")
    w = f.w
    mine = (w.dst == w.n_grid + 4) & (w.src < w.n_grid)
    f.rate[4], f.tag[4] = 1.0, 1.0
    f.first, f.right = 0, 1
    f.birth(4)
    assert np.allclose(f.f.state().w[mine], w.w[mine]) and (f.f.use()[mine] == 0).all()
    assert f.since[4] == f.now and f.rate[4] == 0 and f.tag[4] == 0 and f.odd[4]
    twin = f.twin("lot")
    twin.birth(5)
    assert len(twin.births) == len(f.births) + 1 and f.since[5] != f.now and twin.rule == "lot"


def test_leans_and_held() -> None:
    unit = np.repeat(np.arange(MOST), 2)
    pairs = np.zeros((2, len(BATCHES), 4, len(unit)))
    pairs[:, :, PAIRS[:, 1] == 0] = 0.5
    pairs[:, :, PAIRS[:, 1] == 1] = -0.5
    other, one = leans(unit, pairs)
    assert np.isclose(one, 2) and set(np.unique(other)) == {0.0, 1.0}
    assert (other[:, unit < SEATS] == 1).all() and (other[:, unit // SEATS == 2] == 0).all()
    births = np.full((2, 1, MOST, 2), -1)
    # seat 0 in the second experience and again in the last, seat 1 in the fourth
    births[:, 0, :3] = [[TURN, 0], [SAME * TURN, 1], [(TIMES - 1) * TURN, 0]]
    links = np.zeros((2, 1, len(unit)))
    links[:, 0, unit == 0], links[:, 0, unit == 1] = 0.5, -0.5
    got = held(unit, other, np.array([RARE]), links, births)[0]
    assert got[:, 0].tolist() == [0, 1, 0, 1, 0, 0, 0, 1]
    assert got[:, 1].tolist() == [0, 0, 0, 1, 0, 0, 0, 1]
    assert got[:, 2].tolist() == [0, 0, 0, 2, 0, 0, 0, 2]  # each leans the way of its experience
    assert LONG < TURN


def test_sizes_keep_the_draws_apart() -> None:
    rng = np.random.default_rng(1)
    m = {a: rng.random((5, len(ROWS), TIMES, 3)) for a in MAIN}
    m |= {"fresh": rng.random((5, len(FRESH), SAME + 1, 3)), "one": np.full(5, 0.5)}
    every = sizes(m)
    assert all(v.shape == (5,) for v in every.values())
    for d in range(5):
        one = sizes({k: v[d : d + 1] for k, v in m.items()})
        assert all(np.isclose(one[k][0], every[k][d]) for k in every)
    x = m["tag"]
    assert np.isclose(every["rare_held_tag"][2], 2 * x[2, [0, 2], SAME, 2].mean())
    assert np.isclose(every["late_held_tag"][2], 2 * x[2, [1, 3], TIMES - 1, 2].mean())
    assert set(MAIN) <= set(RULES)
    flat = {f"{k}_{end}": 2.0 for k in every for end in ("low", "high")}
    assert list(lines(flat).values()) == [True, True, False, False, False, True]
    assert list(lines({"late_held_tag_low": 4.0})) == ["4_new_still_taken_in"]  # rules left out
