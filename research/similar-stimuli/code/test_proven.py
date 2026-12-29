"""Hand-run checks: python -m pytest research/similar-stimuli/code/test_proven.py"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent)]

import exp6  # noqa: E402  (before near.py puts surprise-birth, which has one too, on the path)

# isort: split
import numpy as np  # noqa: E402
import pytest  # noqa: E402
from gather import Gather  # noqa: E402
from narrow import Narrow  # noqa: E402
from near import ALIKE, FAN, UseRule, clean  # noqa: E402
from proven import Prove, Proving  # noqa: E402
from second import Second, Seconding  # noqa: E402

RULE = UseRule(idle=0.03, forget=0.25)
NARROW = Narrow(down=0.25, up=0.5)
CUE, REST, OTHER = (2, 7, 12), (4, 9, 14), (0, 6, 11)


def lived(prove: Prove, rights: int) -> Proving:
    """Has learned the cue, and was right about it so often since."""
    life = Proving(5, ALIKE, FAN, NARROW, Gather(), Second(), prove, RULE, 60000)
    for _ in range(rights + 1):
        life.give(clean(CUE), REST, "x")
        life.run(1200)
    return life


def test_counts_what_it_was() -> None:
    life = lived(Prove(), 4)
    e = life.g.entries[life.sparks[0].unit]
    assert (e.right, e.wrong) == (4, 0) and life.verdicts == [4, 0]
    life.give(clean(CUE), OTHER, "y")
    assert (e.right, e.wrong) == (4, 1)


@pytest.mark.parametrize(
    ("by", "right", "wrong", "share"),
    [("times", 10, 90, 0.5), ("ahead", 10, 90, 1.0), ("ahead", 30, 20, 0.5), ("rate", 8, 0, 0.1)],
)
def test_the_share_follows_the_record(by: str, right: int, wrong: int, share: float) -> None:
    life = lived(Prove(by), 0)
    e = life.g.entries[life.sparks[0].unit]
    e.right, e.wrong = right, wrong
    assert np.isclose(life.share(e), share)
    e.now[:] = e.born
    life.lose(e, np.ones(len(e.now), bool))
    assert np.allclose(e.now, e.born * (1 - 0.25 * share))


def test_without_a_record_it_is_the_unit_of_before() -> None:
    lives = []
    for prove in (None, Prove(half=1e15)):
        how = (Gather(), Second(), *((prove,) if prove else ()), RULE, 60000)
        kind = Proving if prove else Seconding
        life = kind(5, ALIKE, FAN, NARROW, *how)
        rng = np.random.default_rng(1)
        for _ in range(25):
            i = int(rng.integers(3))
            cue = tuple(int(x) + i for x in CUE)
            life.give(clean(cue), (REST, OTHER, (1, 5, 10))[i], str(i))
            life.run(1200)
        lives.append((life.rate, life.verdicts, [(s.t, s.fired) for s in life.sparks]))
    assert lives[0] == lives[1] and lives[0][1][1] > 0


def test_a_lot_takes_the_record_of_any_living_unit() -> None:
    life = lived(Prove("times", whose="lot"), 3)
    life.give(clean(OTHER), (1, 5, 10), "y")
    assert len(life.at) == 2
    one, two = (life.g.entries[u] for u in sorted(life.at))
    one.right, two.right = 0, 10
    for _ in range(40):
        life.lose(one, np.zeros(len(one.now), bool))
    assert set(np.round(life.taken[-40:], 6)) == {0.5, 1.0}


def test_the_arms_of_experiment_6() -> None:
    lost = {}
    for arm in exp6.ARMS:
        life = exp6.build(5, arm, 60000, 900)
        life.give(clean(CUE), REST, "x")
        life.run(1200)
        e = life.g.entries[life.sparks[0].unit]
        e.right = 10
        life.lose(e, np.ones(len(e.now), bool))
        lost[arm] = round(float(1 - e.now[0] / e.born[0]), 6)
    assert lost == {"proven": 0.125, "second": 0.25, "lot": 0.125, "soft": 0.125, "still": 0}
