"""Hand-run checks: python -m pytest research/similar-stimuli/code/test_gather.py"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent)]

from gather import Gather, Gathering  # noqa: E402
from narrow import Narrow  # noqa: E402
from near import ALIKE, FAN, UseRule, clean  # noqa: E402

RULE = UseRule(idle=0.03, forget=0.25)
CUE, BESIDE, FAR, REST, OTHER = (2, 7, 12), (3, 8, 13), (0, 5, 10), (4, 9, 14), (1, 6, 11)
CHOSEN = Narrow(down=0.25, up=0.5)


def lived(gather: Gather, comings: list[tuple[tuple[int, ...], tuple[int, ...]]]) -> Gathering:
    life = Gathering(5, ALIKE, FAN, CHOSEN, gather, RULE, 20000)
    for cue, rest in comings:
        life.run(1200)
        life.give(clean(cue), rest, "x")
    life.run(300)
    return life


def whose(life: Gathering, cue: tuple[int, ...], rest: tuple[int, ...]) -> object:
    life.run(1200)
    life.give(clean(cue), rest, "x")
    return life.its


def test_a_cue_a_little_off_finds_the_unit_that_is_there() -> None:
    life = lived(Gather(), [(CUE, REST)])
    first = life.sparks[0]
    assert whose(life, BESIDE, REST) is first
    assert len(life.sparks) == 1


def test_another_cue_or_another_rest_gets_its_own_unit() -> None:
    for cue, rest in ((FAR, REST), (CUE, OTHER)):
        life = lived(Gather(), [(CUE, REST)])
        assert whose(life, cue, rest) is None
        assert len(life.sparks) == 2


def test_with_exact_a_cue_a_little_off_is_nobodys() -> None:
    life = lived(Gather(whose="exact", regain=False), [(CUE, REST)])
    assert whose(life, BESIDE, REST) is None
    assert whose(life, CUE, REST) is life.sparks[0]


def test_a_unit_that_missed_takes_back_no_more_than_it_lost() -> None:
    life = lived(Gather(), [(CUE, REST)])
    s = life.sparks[0]
    e = life.g.entries[s.unit]
    e.now[:] = 0.05 * e.born  # far too little to fire
    life.g.enter(s.unit)
    before = e.now.copy()
    whose(life, BESIDE, REST)
    assert life.missed == 1
    came = np.isin(e.source, life.row[list(BESIDE)])
    assert (e.now[came] >= before[came]).all() and np.array_equal(e.now[~came], before[~came])
    assert before.sum() < e.now.sum() < e.born.sum()


def test_links_that_hold_units_back_survive_a_stimulus_that_comes_again() -> None:
    life = lived(Gather(whose="exact", regain=False), [(CUE, REST), (FAR, OTHER)])
    a, b = (s.unit for s in life.sparks[:2])

    def between() -> int:
        s = life.g.state()
        return int((np.isin(s["src"], (a, b)) & np.isin(s["dst"], (a, b))).sum())

    had = between()
    assert had > 0
    whose(life, CUE, REST)
    assert between() == had
