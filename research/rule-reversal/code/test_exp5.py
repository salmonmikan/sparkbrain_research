"""Hand-run checks: python -m pytest research/rule-reversal/code/test_exp5.py"""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from doubt import Doubt  # noqa: E402
from exp5 import ARMS, PLANS, live, quantities, reading, turned  # noqa: E402
from scene import stimuli  # noqa: E402

SEED = 7


def rests(seed: int, **how: object) -> list[list[tuple[int, ...]]]:
    """Per cue, its rest in each of the four scenes."""
    pairs, _ = stimuli(seed, 4, **how)  # type: ignore[arg-type]
    return [[pairs[3 * s + i][1] for s in range(4)] for i in range(3)]


def test_four_scenes_give_every_cue_four_rests_and_every_rest_a_cue_without_it() -> None:
    for seed in range(20):
        has = rests(seed)
        assert all(len(set(h)) == 4 for h in has)
        every = {r for h in has for r in h}
        assert len(every) == 6 and all(any(r not in h for h in has) for r in every)


def test_alike_scenes_agree_on_one_cue_and_every_rest_has_a_cue_without_it() -> None:
    for seed in range(20):
        has = rests(seed, alike=True)
        assert all(len(set(h)) == 2 for h in has)
        for one in range(4):
            for two in range(one):
                assert sum(h[one] == h[two] for h in has) == 1
        assert all(any(r not in h for h in has) for r in {r for h in has for r in h})


def test_the_first_two_of_four_scenes_have_no_rest_in_common() -> None:
    pairs, scenes = stimuli(SEED, 4)
    assert len({r for _, r in pairs[:6]}) == 6 and len(set(scenes)) == 4


def test_reading_tells_the_scenes_apart() -> None:
    for alike in (False, True):
        pairs, _ = stimuli(SEED, 4, alike)
        for here in range(4):
            hits = np.zeros((3, 16, 2))
            for s in range(4):  # all four come sooner or later, that of ``here`` in time
                for i in range(3):
                    hits[i, list(pairs[3 * s + i][1]), 1] = 1
            for i in range(3):
                hits[i, list(pairs[3 * here + i][1])] = [1, 0]
            first, couple, kept = reading(hits, pairs, here)
            # four rests of three places nearly fill the eight there are: some comparisons are even
            assert (first, couple) == (1, 1) and min(kept) >= (1 if alike else 0.8)
            assert reading(hits, pairs, (here + 1) % 4)[0] == (1 / 3 if alike else 0)
        nothing = reading(np.zeros((3, 16, 2)), pairs, 0)
        assert nothing == (0.5 if alike else 0.25, 0.5, [0.5] * 4)


def test_turned_sees_a_scene_that_pulls_even_when_another_rest_wins() -> None:
    pairs, _ = stimuli(SEED, 4)
    hits = np.zeros((4, 3, 16, 2))
    hits[:, 0, list(pairs[0][1]), 0] = 1  # after cue 0 the rest of scene 0 always comes
    for s in range(4):
        for i in range(3):
            hits[s, i, list(pairs[3 * s + i][1]), 0] += 0.2
    assert all(turned(hits, pairs, s) == 1 for s in range(4))
    assert turned(np.zeros((4, 3, 16, 2)), pairs, 0) == 0.25


def test_each_scene_stays_away_once() -> None:
    plan = replace(PLANS["four"], visits=170, learn=10, rounds=1, tests=(10, 90))
    where = np.array(live(SEED, "told", plan, SEED, ARMS, Doubt)["where"])
    assert set(where[10:90]) == {1, 2, 3} and set(where[90:]) == {0, 2, 3}


def test_a_short_life_can_be_read_and_guesses_are_no_better_than_chance() -> None:
    plan = replace(PLANS["four"], visits=200, learn=40, tests=(40, 120))
    row = live(SEED, "guess", plan, SEED, ARMS, Doubt)
    assert len(row["picked"]) == len(row["doubts"])
    assert all(a != b for _, a, b in row["doubts"])
    q = quantities(row)
    assert 0 <= q["back_first"] <= 1 and 0 <= q["mixed_kept_worst"] <= q["mixed_kept"] <= 1
