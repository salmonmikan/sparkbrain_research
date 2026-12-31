"""Run by hand: python -m pytest research/runtime-endurance/code/test_late.py"""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent)]

from late import FORMS, LateLife  # noqa: E402
from life import ARMS, Life  # noqa: E402

ONE = ((0, 1, 2), (8, 9, 10))
TWO = ((0, 1, 2), (11, 12, 13))


def lived(life: Life, *what: tuple) -> list[tuple[float, int]]:
    out = life.run(3000, every=True)
    for p, times in what:
        for _ in range(times):
            life.pair(p)
            out += life.run(1000, every=True)
    return out


def test_without_the_rule_it_is_the_same_life() -> None:
    a, b = Life(ARMS["full"], 5, 7), LateLife(FORMS["full"], 5, 7)
    assert lived(a, (ONE, 12), (TWO, 12)) == lived(b, (ONE, 12), (TWO, 12))
    assert all(np.array_equal(x, y) for x, y in zip(a.state(), b.state(), strict=True))


def outgoing(life: Life, unit: int) -> np.ndarray:
    w, _, src, *_ = life.state()
    return w[src == unit]


def test_the_wrong_one_is_held_back_and_keeps_its_links() -> None:
    life = LateLife(FORMS["full-stay"], 5, 7)
    lived(life, (ONE, 12))
    (old,) = [s for s in life.sparks if s.cue.now == sorted(life.receptors[p] for p in ONE[1])]
    assert life.held[old.number] == 0
    before = outgoing(life, old.unit)
    lived(life, (TWO, 2))
    assert life.held[old.number] >= 0.5
    after = outgoing(life, old.unit)
    assert len(after) == len(before) and (after > 0.8 * before).all()
    life.run(400_000)
    assert life.held[old.number] >= 0.5  # nothing comes: it stays
    lived(life, (ONE, 2))
    assert life.held[old.number] < 0.5  # its own rest came again


def test_what_it_says_comes_later() -> None:
    """Without noise in the comparison: the same frozen moment, held back or not."""
    life = LateLife(FORMS["full-stay"], 5, 7)
    lived(life, (ONE, 12))
    mine = [life.receptors[p] for p in ONE[1]]
    when = []
    for h in (0.0, 1.0):
        first = []
        for k in range(20):
            twin = life.copy(100 + k, learns=False)
            for s in twin.sparks:
                twin._hold(s, h)
            twin.run(200)
            t = twin.t
            twin.inject([(0.0, r, 3.0) for r in ONE[0]])
            first += [a - t for a, u in twin.run(40, every=True) if u in mine and a - t > 15]
        when.append(np.quantile(first, 0.1))
    assert 6.5 < when[1] - when[0] < 7.5


def test_held_back_wears_off_if_asked() -> None:
    life = LateLife(replace(FORMS["full-late"], ease_s=60.0), 5, 7)
    lived(life, (ONE, 12), (TWO, 3))
    assert max(life.held.values()) >= 0.5
    life.run(120_000)
    assert max(life.held.values()) < 0.5


def test_a_copy_holds_back_the_same_ones() -> None:
    life = LateLife(FORMS["full-stay"], 5, 7)
    lived(life, (ONE, 12), (TWO, 3))
    twin = life.copy(1, learns=True)
    twin._hold(twin.sparks[0], 0.3)
    assert life.held != twin.held or life.held[life.sparks[0].number] == 0.3


def test_weakening_stops_at_its_floor() -> None:
    life = LateLife(FORMS["full-weak"], 5, 7)
    lived(life, (ONE, 12))
    old = life.sparks[0].unit
    before = outgoing(life, old).max()
    lived(life, (TWO, 15))
    assert outgoing(life, old).max() < 0.6 * before


def test_wired_anew_it_is_still_held_back() -> None:
    life = LateLife(FORMS["full-spoke"], 5, 7)
    lived(life, (ONE, 12))
    (s,) = [s for s in life.sparks if s.cue.now == sorted(life.receptors[p] for p in ONE[1])]
    mine, when = [life.receptors[p] for p in ONE[1]], []
    for h in (0.0, 1.0):
        first = []
        for k in range(20):
            twin = life.copy(100 + k, learns=False)
            (its,) = [x for x in twin.sparks if x.number == s.number]
            twin._hold(its, h)
            # its own cue and rest came, but it is not judged: as when it did not fire in time
            twin._learn_cue(its, twin.t, {u: twin.t - 24.0 for u in its.cue.before})
            twin.run(200)
            t = twin.t
            twin.inject([(0.0, r, 3.0) for r in ONE[0]])
            first += [a - t for a, u in twin.run(40, every=True) if u in mine and a - t > 15]
        when.append(np.quantile(first, 0.1))
    assert 6.5 < when[1] - when[0] < 7.5


def test_an_ear_settles_on_what_its_cue_has_in_common() -> None:
    """No two cues are the same, each has two of the three places it is meant to have."""
    life, rng = LateLife(FORMS["refill-ear"], 5, 7), np.random.default_rng(5)
    for _ in range(60):
        lost = int(rng.integers(3))
        cue = tuple(p for p in (0, 1, 2) if p != lost) + (int(rng.integers(3, 8)),)
        lived(life, ((cue, ONE[1]), 1))
    old = life.sparks[0]
    assert {life.receptors.index(u) for u in old.source} <= {0, 1, 2}
    assert old.enough <= 2


def test_without_a_rival_nothing_is_wrong() -> None:
    held = []
    for form in ("refill-ear-stay", "refill-ear-rival"):
        life = LateLife(FORMS[form], 5, 7)
        lived(life, (ONE, 12))
        n = life.sparks[0].number
        lived(life, (((0, 1, 5), (11, 12, 13)), 1), (((0, 1, 6), (12, 13, 14)), 1))
        held.append(life.held[n])
    assert held[0] >= 0.5 > held[1]


def foretells(life: LateLife, places: tuple[int, ...]) -> int:
    (s,) = [s for s in life.sparks if s.cue.now == sorted(life.receptors[p] for p in places)]
    return s.number


def test_a_touch_that_holds_two_cues_is_the_one_foretold_best() -> None:
    """What follows ONE and ``other`` shares two places. TWO took ONE's place. Then other's cue
    comes with places more, so that ONE's is in it as well."""
    other = ((0, 5, 6), (8, 9, 14))
    held = {}
    for form in ("refill-ear-same", "refill-ear-best"):
        life = LateLife(FORMS[form], 5, 7)
        lived(life, (ONE, 12), (other, 12), (TWO, 12))
        one, two = foretells(life, ONE[1]), foretells(life, TWO[1])
        assert life.held[one] >= 0.5 > life.held.get(two, 0.0)
        lived(life, (((0, 1, 2, 5, 6), other[1]), 4))
        held[form] = [life.held[one] >= 0.5, life.held.get(two, 0.0) >= 0.5]
    assert held == {"refill-ear-same": [False, True], "refill-ear-best": [True, False]}
