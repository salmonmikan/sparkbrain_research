"""Hand-run checks: python -m pytest research/scene-or-rule/code/test_spare.py"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import outgrow  # noqa: E402
from clear import Clear, Clearing  # noqa: E402
from spare import Spare, Sparing  # noqa: E402
from test_change import World  # noqa: E402

SEED = 5


def grown(shape: Sparing) -> World:
    w = World(Spare(SEED, shape, 2_000_000, SEED))
    for s in w.rng.integers(0, 4, 200).tolist():
        w.visit(s)
        if all(any(w.has(e) == w.three(k) for e in w.life.ears) for k in range(4)):
            return w
    raise AssertionError("not every scene got a seat")


def test_a_seat_still_takes_the_changed_rule() -> None:
    w = grown(Sparing())
    life = w.life
    ear = next(e for e in life.ears if w.has(e) == w.three(0))
    for _ in range(16):
        w.visit(4)
        if life.bent:
            break
    assert [e for _, e, *_ in life.bent] == [ear] and w.has(ear) == w.three(4)


def test_a_pair_of_another_seat_that_came_whole_lately_is_not_counted() -> None:
    """Asked of ``count`` itself: two of the last three pairs are another seat's."""
    for fresh, counted in ((120.0, False), (0.0, True)):
        w = grown(Sparing(fresh=fresh))
        life = w.life
        w.visit(1)  # its three pairs come whole
        seat = next(e for e in life.ears if w.has(e) == w.three(1))
        others = [e for e in life.ears if e != seat and w.has(e) in map(w.three, (0, 2, 3))]
        last = life.three()
        assert len(last) == 3 and all(life.says[u][seat] > 0 for u in last)
        unit, ear = next((u, e) for u in last for e in others if life.says[u][e] <= 0)
        # one of the two others was out of rule: no seat has all three
        for e in life.ears:
            life.says[next(u for u in last if u != unit)][e] = 0.0
        life.strain.clear()
        life.count(unit, ear, unit)
        assert bool(life.strain) is counted


def test_without_fresh_it_is_clear() -> None:
    got = []
    for kind, shape in ((Clear, Clearing()), (Spare, Sparing(fresh=0))):
        life = kind(SEED, shape, 400_000, SEED)
        w = World(life)
        for s in (0, 1, 2, 3, 0, 4, 4, 1, 2, 0):
            w.visit(s)
        got.append((life.strained, life.g.state()["w"].tolist()))
    assert got[0] == got[1]


def test_every_scene_goes_away_once_and_the_rows_can_be_read() -> None:
    outgrow.PLANS["tiny"] = outgrow.Away(8, 4, 8, 2, ("spare",), 5, 6, odd=0.1, rounds=4)
    try:
        row = outgrow.job((SEED, "spare", "tiny"))
        q = outgrow.quantities(row)
    finally:
        del outgrow.PLANS["tiny"]
    turn = 8 + 8 * 4
    assert sorted(row["gone_scenes"]) == [0, 1, 2, 3] and len(row["where"]) == turn + 4 * 11
    for k, s in enumerate(row["gone_scenes"]):
        part = row["where"][turn + 11 * k :][:11]
        assert s not in part[:5] and part[5] == part[7] == s
    assert len(row["seats"]) == 9 + 8 and np.all(np.diff(row["began"]) > 0)
    assert {"away_seat", "knows_after", "bends_off", "grew", "many", "first"} <= set(q)
