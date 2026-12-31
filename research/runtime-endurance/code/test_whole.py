"""whole.py and judge6.py: the sets of the day, a Spark that stays loud, and the lines."""

from __future__ import annotations

import judge6
import numpy as np
import pytest
import whole
from day import MINUTE, come

FORM = "refill-ear-best"


def test_the_sets() -> None:
    sets = whole.Sets(3)
    cues = [p[0] for p in sets.lasting]
    assert len(cues) == len(set(cues)) == 24
    for back, r in enumerate(sets.r[1:]):
        for (cue, rest), first, before in zip(r, sets.r[0], sets.r[back], strict=True):
            assert cue == first[0]
            assert len(set(rest) & set(first[1])) <= 1 and len(set(rest) & set(before[1])) <= 1
    one = sets.fresh([])
    assert not {p[0] for p in sets.fresh(one)} & {p[0] for p in one + sets.lasting}


def grown(arm: str) -> whole.Day:
    life = whole.Day(arm, 7, 0.0)
    life.run(1000)
    come(life, whole.Sets(7).S, "S", MINUTE, np.random.default_rng(1))
    return life


def loud(life: whole.Day) -> dict[int, float]:
    w, _, src = life.links()
    return {s.number: float(w[src == s.unit].max()) for s in life.sparks}


def test_a_firm_spark_is_as_loud_until_it_dies() -> None:
    """The same until the end of the visit; then it is not quieter, and dies at the same time."""
    lives = {arm: grown(FORM + arm) for arm in ("", whole.FIRM, whole.KEEPS)}
    push = lives[""].birth.push
    assert len(lives[""].sparks) >= 3
    for _ in range(3):
        for life in lives.values():
            life.run(4 * MINUTE)
        assert all(x == pytest.approx(push) for x in loud(lives[whole.FIRM]).values())
        assert all(x < 0.9 * push for x in loud(lives[""]).values())
    for arm in ("", whole.FIRM):
        lives[arm].run(120 * MINUTE)
        assert not lives[arm].sparks
    died = [sorted(at for _, _, at in lives[a].deaths)[-1] for a in ("", whole.FIRM)]
    assert died[1] == pytest.approx(died[0], rel=0.1)
    assert len(lives[whole.KEEPS].sparks) >= 3
    assert all(x == pytest.approx(push) for x in loud(lives[whole.KEEPS]).values())


def test_the_words() -> None:
    assert judge6.t_at(35) == pytest.approx(2.634, abs=0.002)  # 98.75 %
    assert judge6.t_at(10, 0.95) == pytest.approx(2.228, abs=0.001)
    assert judge6.word([0.2, 0.1, 0.3]) == "yes"
    assert judge6.word([0.2, -0.1, 0.5]) == "open"
    assert judge6.word([-0.2, -0.3, -0.1]) == "no"
    assert judge6.word([1.0, 0.9, 1.05], 1.1, above=False) == "yes"
    assert judge6.word([1.3, 1.2, 1.4], 1.1, above=False) == "no"


def test_all_in_one_life_asks_for_the_counts_and_the_firing_too() -> None:
    of = {f"{k}__24": 0.2 for k in ("learn", "hour", "six", "new_ten", "back_ten")}
    of |= {"forget__24": -0.2, "sparks_grows__24": 1.0, "links_grows__24": 1.0}
    one = {"of": of, "hz": [5.0] * 150, "top_hz": 40.0}
    assert judge6.everything(one, 24)
    assert not judge6.everything(one | {"of": of | {"sparks_grows__24": 1.4}}, 24)
    assert not judge6.everything(one | {"hz": [5.0] * 100 + [0.5] * 50}, 24)
    assert not judge6.everything(one | {"top_hz": 120.0}, 24)
