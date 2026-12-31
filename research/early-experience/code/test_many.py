"""Checks for experiment 10 of early-experience: the kinds, sharing the seats, what is held."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import many  # noqa: E402
from early import LEFT, RIGHT  # noqa: E402
from keep import SEATS, YOUNG, wiring  # noqa: E402
from many import AT, FULL, LIVES, TIMES, USUAL, L, Long, R, held, leans  # noqa: E402
from notice import LONG, TURN  # noqa: E402
from supply import PER_BIRTH  # noqa: E402


def test_the_lives() -> None:
    assert FULL == 1 + SEATS // PER_BIRTH
    for life in LIVES:
        assert [life[k] for k in AT] in ([L, R], [R, L])
        assert all(life[k] == USUAL for k in range(TIMES) if k not in AT)


def quiet(rule: str) -> Long:
    f = Long(wiring(41), 1, rule, 41, np.zeros(0, dtype=int))
    f.births = [(0, s) for s in range(SEATS)]
    f.now = 10 * TURN
    return f


def test_what_comes() -> None:
    f = quiet("oldest")
    usual, left, right = (f.places(3, what) for what in (USUAL, L, R))
    assert usual[LONG:] == left[LONG:]  # the same rest
    assert usual[:LONG].count(LEFT) == usual[:LONG].count(RIGHT) == LONG // 2
    assert left[:LONG].count(LEFT) == right[:LONG].count(RIGHT) == 0.9 * LONG


def test_sharing_takes_from_the_biggest_group() -> None:
    f = quiet("share")
    f.since[:SEATS] = np.repeat([2, 3, 4], [6, 4, 2]) * TURN
    f.tag[:SEATS] = np.repeat([2.4, 1.9, 1.5], [6, 4, 2])  # worth .23, .23, .25 each
    assert f.seat() < 10
    f.tag[:SEATS] = np.repeat([2.4, 2.4, 1.5], [6, 4, 2])
    assert f.seat() < 6  # as unusual, but six of them
    f.tag[10:12] = 0.9  # born when all was as usual
    assert f.seat() in (10, 11)
    f.since[10:12] = f.now - YOUNG + 1  # not judged yet
    assert f.seat() < 6
    f.since[:SEATS] = f.now
    f.since[7] -= 1
    assert f.seat() == 7


def test_of_the_same_worth_the_one_that_learned_least_goes() -> None:
    f = quiet("best")
    f.since[:SEATS], f.tag[:SEATS] = np.repeat([2, 3], 6) * TURN, 2.0
    f.moved = lambda: np.arange(SEATS)[::-1].astype(float)  # type: ignore[method-assign]
    assert f.seat() == 11


def test_held_is_one_for_its_own_and_minus_one_for_the_other() -> None:
    unit = np.repeat(np.arange(SEATS), 4)
    pairs = np.zeros((2, 3, len(unit)))  # seeds x (L, R, usual) x links
    pairs[:, L, ::4] = pairs[:, R, 1::4] = 1.0
    pairs[:, USUAL] = pairs[:, :2].mean(1)
    _, _, one = leans(unit, pairs)
    assert np.isclose(one, 2)
    births = np.full((2, 2, 8, 2), -1)
    births[:, :, :3] = [[AT[0] * TURN, 0], [AT[1] * TURN, 1], [AT[1] * TURN, 2]]
    links = np.repeat(pairs[:, USUAL][:, None], 2, 1)
    for n, life in enumerate(LIVES):
        for seat, what in ((0, life[AT[0]]), (1, life[AT[1]])):  # seat 2 learned nothing
            links[:, n, unit == seat] = pairs[:, what][:, unit == seat]
    got = held(unit, pairs, links, births)
    assert got[:, 0].tolist() == [1, 2, 0]
    assert np.allclose(got[:, 1] / one, [1, 1, 0])
    assert got[0, 2] == 0  # one unit is not enough
    births[:, :, 3] = [AT[0] * TURN, 3]
    assert held(unit, pairs, links, births)[0, 2] == 1


def test_parts_of_other_rules_are_refused(tmp_path: Path) -> None:
    done = {"wirings": [1], "seeds": [2], "lives": {(1, 2, "pairs"): (np.zeros(3),)}}
    for a in ("oldest", "oldest_0", "tag", "tag_0"):
        done["lives"][1, 2, a] = (np.zeros(3), np.zeros(3), np.zeros(3))
    many.save(tmp_path / "1_2.npz", done)
    got = many.experiment([1], [2], ["oldest", "tag"], 1, tmp_path)
    assert set(got["lives"]) == set(done["lives"])
    with pytest.raises(ValueError, match="other rules"):
        many.experiment([1], [2], ["oldest", "lot"], 1, tmp_path)
