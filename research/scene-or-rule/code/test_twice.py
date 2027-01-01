"""Hand-run checks: python -m pytest research/scene-or-rule/code/test_twice.py"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from spare import Spare, Sparing  # noqa: E402
from test_change import World  # noqa: E402
from twice import Doubling, Twice  # noqa: E402

SEED = 5


def grown(shape: Doubling) -> World:
    w = World(Twice(SEED, shape, 2_000_000, SEED))
    for s in w.rng.integers(0, 4, 200).tolist():
        w.visit(s)
        if all(any(w.has(e) == w.three(k) for e in w.life.ears) for k in range(4)):
            return w
    raise AssertionError("not every scene got a seat")


def test_a_seat_still_takes_the_changed_rule() -> None:
    w = grown(Doubling())
    life = w.life
    ear = next(e for e in life.ears if w.has(e) == w.three(0))
    for _ in range(16):
        w.visit(4)
        if life.bent:
            break
    assert [e for _, e, *_ in life.bent] == [ear] and w.has(ear) == w.three(4)


def test_a_seat_that_came_whole_in_one_visit_excuses_nothing() -> None:
    """Asked of ``count`` itself: two of the last three pairs are another seat's."""
    for visits, counted in ((1, True), (2, False)):
        w = grown(Doubling())
        life = w.life
        life.wholes.clear()
        for k in range(visits):
            w.visit(1)
            if k < visits - 1:
                w.visit(2)
        seat = next(e for e in life.ears if w.has(e) == w.three(1))
        assert len(life.wholes[seat]) == visits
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


def test_once_is_spare() -> None:
    got = []
    for kind, shape in ((Spare, Sparing()), (Twice, Doubling(times=1, apart=0.0))):
        life = kind(SEED, shape, 400_000, SEED)
        w = World(life)
        for s in (0, 1, 2, 3, 0, 4, 4, 1, 2, 0):
            w.visit(s)
        got.append((life.strained, life.g.state()["w"].tolist()))
    assert got[0] == got[1]
