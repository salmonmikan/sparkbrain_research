"""Hand-run checks: python -m pytest research/similar-stimuli/code/test_narrow.py"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent)]

from narrow import Narrow, Narrowing  # noqa: E402
from near import ALIKE, FAN, Alike, UseRule, clean  # noqa: E402

RULE = UseRule(idle=0.03, forget=0.25)
CUE, REST, OTHER = (2, 7, 12), (4, 9, 14), (0, 5, 10)


def follow(life: Alike, rests: list[tuple[int, ...]]) -> Alike:
    for rest in rests:
        life.run(1200)
        life.give(clean(CUE), rest, "x")
    life.run(300)
    return life


def into(life: Narrowing, unit: int) -> dict[int, set[float]]:
    s = life.g.state()
    got: dict[int, set[float]] = {}
    for u, w in zip(s["src"][s["dst"] == unit], s["w"][s["dst"] == unit], strict=True):
        if 0 <= u < 128:
            got.setdefault(int(u), set()).add(float(w))
    return got


def test_without_narrowing_it_is_the_same_life() -> None:
    a = follow(Alike(5, ALIKE, FAN, RULE, 12000), [REST, REST, OTHER, REST])
    b = follow(Narrowing(5, ALIKE, FAN, Narrow(), RULE, 12000), [REST, REST, OTHER, REST])
    assert len(a.sparks) == len(b.sparks) >= 1
    assert [s.fired for s in a.sparks] == [s.fired for s in b.sparks]
    assert a.rate == b.rate
    assert np.array_equal(a.g.state()["w"], b.g.state()["w"])


def test_the_first_unit_loses_when_wrong_and_the_field_holds_what_python_says() -> None:
    life = Narrowing(5, ALIKE, FAN, Narrow(down=0.25), RULE, 20000)
    follow(life, [REST, REST])
    first = next(iter(life.at))
    e = life.g.entries[first]
    assert np.array_equal(e.now, e.born) and e.side.any() and life.verdicts[0] >= 1
    follow(life, [OTHER] * 4)
    assert life.verdicts[1] >= 1
    assert e.now[~e.side].sum() < e.born[~e.side].sum() and (e.now <= e.born).all()
    field = into(life, first)
    assert field == {int(u): {float(w)} for u, w in zip(e.source, e.now, strict=True)}


def test_right_gives_back_no_more_than_was_lost() -> None:
    life = Narrowing(5, ALIKE, FAN, Narrow(down=0.25, up=0.5), RULE, 9000)
    follow(life, [REST])
    e = life.g.entries[next(iter(life.at))]
    whole, used = e.born.sum(), ~e.side
    life.lose(e, used)
    low = e.now.sum()
    assert low < whole
    used[np.nonzero(used)[0][0]] = False  # one entry was not at work this time
    kept = e.now.copy()
    life.gain(e, used)
    assert np.isclose(e.now.sum(), whole - (whole - low) / 2)
    assert (e.now[used] > kept[used]).all() and np.array_equal(e.now[~used], kept[~used])
