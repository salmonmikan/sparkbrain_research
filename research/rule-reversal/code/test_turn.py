"""Hand-run checks: python -m pytest research/rule-reversal/code/test_turn.py"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from run import ARMS, PLANS, live  # noqa: E402
from turn import GAP, OWN, RULE, Life, Turning, Way, lead, stimuli  # noqa: E402


def follow(life: Life, seed: int, kinds: str) -> Life:
    pairs = stimuli(seed)
    life.run(500)
    for kind in kinds:
        cue, rest = pairs[3 * (kind == "Y")]
        life.touch(cue, "cue")
        life.run(GAP - 2)
        life.touch(rest, kind)
        life.run(1000)
    return life


def test_own_is_surprise_births_life() -> None:
    one = follow(Turning(3, Way(), 9000, 3), 3, "XXYYXX")
    two = follow(Life(3, OWN, RULE, 9000, 3), 3, "XXYYXX")
    assert one.rate == two.rate and np.array_equal(one.g.state()["w"], two.g.state()["w"])
    assert [s.label for s in one.sparks] == ["X", "Y"]


@pytest.mark.parametrize("one", ["overwrite", "add"])
def test_one_unit_per_cue(one: str) -> None:
    life = follow(Turning(3, Way(one=one), 16000, 3), 3, "XXX" + "Y" * 8)
    old, new = (life.row[list(p[1])].tolist() for p in (stimuli(3)[0], stimuli(3)[3]))
    assert len(life.sparks) == 1
    w = life.weights(life.sparks[0].unit)
    assert min(w[u] for u in new) > 0.8 * OWN.push
    kept = [w[u] for u in old if u not in new]
    if one == "add":
        assert min(kept) > 0.6 * OWN.push
    else:  # moved: what one side gained the other lost
        assert max(kept) < 0.15 * OWN.push
        share = life.share[life.sparks[0].unit]
        assert share[new[0]] + share[next(u for u in old if u not in new)] == pytest.approx(1.0)


def test_a_wrong_unit_gets_weaker_and_comes_back() -> None:
    life = follow(Turning(3, Way(doubt=0.3), 16000, 3), 3, "XXX" + "Y" * 6)
    first = life.sparks[0]
    assert max(life.weights(first.unit).values()) < 0.6 * OWN.push
    follow(life, 3, "X")
    assert max(life.weights(first.unit).values()) > 0.9 * OWN.push


def test_the_same_life_twice() -> None:
    a, b = (live(1, "own", PLANS["flips"], 1) for _ in range(2))
    assert a == b


def test_lead() -> None:
    pairs = stimuli(0)
    hits = np.zeros((6, 16))
    for i in range(3):
        hits[i, list(pairs[i + 3][1])] = 1
    assert lead(hits, pairs, (3, 4, 5), (0, 1, 2)) == 1.0
    assert lead(np.zeros((6, 16)), pairs, (3, 4, 5), (0, 1, 2)) == 0.5


def test_arms_share_the_first_phase() -> None:
    assert ARMS["gone"].way == ARMS["stay"].way == ARMS["own"].way
