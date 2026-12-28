"""Hand-run checks: python -m pytest research/similar-stimuli/code/test_near.py"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent)]

import near  # noqa: E402
from near import (  # noqa: E402
    ALIKE,
    FAN,
    GAP,
    OWN,
    SPLIT,
    Alike,
    Fan,
    Life,
    UseRule,
    alter,
    clean,
    clone,
    different,
    on_or_next,
    world,
)

RULE = UseRule(idle=0.03, forget=0.25)


def test_without_extras_it_is_the_life_of_surprise_birth() -> None:
    cue, rest = (2, 7, 12), (4, 9, 14)
    a, b = Alike(5, OWN, Fan(), RULE, 9000), Life(5, OWN, RULE, 9000)
    for _ in range(4):
        a.run(1500)
        a.give(clean(cue), rest, "x")
        b.run(1500)
        b.touch(cue, "x:cue")
        b.run(GAP - 2)
        b.touch(rest, "x")
    a.run(500)
    b.run(500)
    assert len(a.sparks) == len(b.sparks) >= 1
    assert [s.fired for s in a.sparks] == [s.fired for s in b.sparks]
    assert a.rate == b.rate
    assert np.array_equal(a.g.state()["w"], b.g.state()["w"])


def test_a_clone_goes_on_exactly_as_the_original() -> None:
    life = Alike(6, ALIKE, FAN, RULE, 6000)
    life.run(1000)
    life.give(clean((2, 7, 12)), (4, 9, 14), "x")
    twin = clone(life.g)
    for one, two in zip(life.g.run(800), twin.run(800), strict=True):
        assert np.array_equal(one, two)


def test_born_units_hold_each_other_back() -> None:
    life = Alike(6, ALIKE, FAN, RULE, 9000)
    for cue, rest in (((1, 6, 11), (3, 8, 13)), ((3, 8, 13), (1, 6, 11))):
        life.run(1500)
        life.give(clean(cue), rest, "x")
    s = life.g.state()
    here = list(life.at)
    assert len(here) >= 2
    among = np.isin(s["src"], here) & np.isin(s["dst"], here)
    assert among.sum() == len(here) * (len(here) - 1)
    assert (s["w"][among] < 0).all() and min(here) >= SPLIT


def test_alterations_and_worlds_are_what_they_say() -> None:
    rng = np.random.default_rng(0)
    for _ in range(200):
        cues, rests, foils = world(rng)
        assert all(different(cues[i], cues[j]) for i, j in ((0, 1), (0, 2), (1, 2), (0, 3), (1, 3)))
        assert len(set(cues[2]) & set(cues[3])) == 2
        assert all(on_or_next(r, c) == 0 for r, c in zip(rests, cues, strict=True))
        assert all(different(f, c) for f in foils for c in cues)
        for c in cues:
            assert len(alter("drop1", c, rng).places) == 2
            assert len(alter("drop2", c, rng).places) == 1
            for n in (1, 2, 3):
                x = alter(f"shift{n}", c, rng).places
                assert len(set(x)) == 3 and on_or_next(x, c) == 3
                assert sum(abs(p - q) for p, q in zip(sorted(x), c, strict=True)) == n
            assert on_or_next(alter("far1", c, rng).places, c) == 2
            assert sorted(alter("spread4", c, rng).at) == [0, 4, 8]


def test_the_due_time_is_the_same_for_every_cue(monkeypatch) -> None:
    life = Alike(6, ALIKE, FAN, RULE, 9000)
    cue, rest = (2, 7, 12), (4, 9, 14)
    for _ in range(4):
        life.run(1200)
        life.give(clean(cue), rest, "x")
    life.run(500)
    asked = [clean(cue), alter("spread8", cue, np.random.default_rng(0))]
    seen: list[np.ndarray] = []
    real = near.together
    monkeypatch.setattr(near, "together", lambda t, u, r: seen.append(t) or real(t, u, r))
    hits, late = near.came(life, asked, [rest], 5, 1)
    start = 200  # a copy begins at 0 and runs this long before the cue
    lengths = [max(t - start) for t in seen]
    planned, longer = lengths[0::4] + lengths[1::4] + lengths[2::4], lengths[3::4]
    assert max(planned) <= near.DUE[1] < max(longer) <= near.DUE[1] + 16
    assert min(min(t) for t in seen) >= start + near.DUE[0]
    assert (hits[0] == late[0]).all() and (hits <= late).all()
