"""Hand-run checks: python -m pytest research/similar-stimuli/code/test_second.py"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent)]

from gather import Gather  # noqa: E402
from narrow import Narrow  # noqa: E402
from near import ALIKE, FAN, UseRule, clean  # noqa: E402
from second import Second, Seconding  # noqa: E402

RULE = UseRule(idle=0.03, forget=0.25)
CUE, BESIDE, REST = (2, 7, 12), (3, 8, 13), (4, 9, 14)


def lived(second: Second) -> Seconding:
    """Has learned the cue once."""
    narrow = Narrow(down=0.25, up=0.5)
    life = Seconding(5, ALIKE, FAN, narrow, Gather(), second, RULE, 30000)
    come(life, CUE)
    assert len(life.sparks) == 1
    return life


def come(life: Seconding, cue: tuple[int, ...], deaf: bool = False) -> None:
    """The cue comes; if ``deaf``, no born unit there now can fire for it."""
    if deaf:
        for s in life.at.values():
            life.g.entries[s.unit].now[:] = 0.05 * life.g.entries[s.unit].born
            life.g.enter(s.unit)
    life.run(1200)
    life.give(clean(cue), REST, "x")


def test_no_second_while_the_first_fires() -> None:
    life = lived(Second())
    for _ in range(3):
        come(life, CUE)
    assert life.said(life.its, life.g.t - 2) and len(life.sparks) == 1


def test_a_miss_gives_a_second_that_listens_to_what_came() -> None:
    life = lived(Second())
    first = life.g.entries[life.sparks[0].unit]
    come(life, BESIDE, deaf=True)
    assert len(life.sparks) == 2 and life.seconds == 1
    assert set(life.sparks[1].source.tolist()) <= set(life.row[list(BESIDE)].tolist())
    assert (first.now <= 0.05 * first.born + 1e-9).all()  # the first took nothing back


def test_never_a_third_unless_any_number_may_be() -> None:
    for most, there in ((2, 2), (0, 3)):
        life = lived(Second(most=most))
        come(life, CUE, deaf=True)
        come(life, CUE, deaf=True)
        assert len(life.sparks) == there


def test_waiting_counts_misses_in_a_row() -> None:
    life = lived(Second(after=2))
    come(life, CUE, deaf=True)
    assert len(life.sparks) == 1
    e = life.g.entries[life.sparks[0].unit]
    e.now[:] = e.born  # hears again: the count starts anew
    life.g.enter(life.sparks[0].unit)
    come(life, CUE)
    come(life, CUE, deaf=True)
    assert len(life.sparks) == 1
    come(life, CUE, deaf=True)
    assert len(life.sparks) == 2
