"""Checks of experiment 7's code (not of its results)."""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import place  # noqa: E402
import rear  # noqa: E402

SEED, MS = 17090, 60_000


def test_every_world_is_touched_at_the_same_times_as_experiment_1() -> None:
    times = [t for t, _ in rear.strokes(SEED, "S", MS)]
    for world in ("T", "L8", "R8", "M"):
        assert [t for t, _ in place.strokes(SEED, world, MS)] == times
    assert place.strokes(SEED, "N", MS) == [] and place.strokes(SEED, "0", MS) == []


def test_a_stroke_stays_in_one_place_and_the_shares_are_as_named() -> None:
    for world, share in place.SHARE_LEFT.items():
        if world == "M":
            continue
        made = place.strokes(SEED, world, MS)
        left = 0
        for _, four in made:
            assert sorted(four) == list(range(min(four), min(four) + 4))
            assert max(four) <= 7 or min(four) >= 8
            left += max(four) <= 7
        assert abs(left / len(made) - share) < 0.08


def test_the_world_without_places_touches_each_receptor_as_often_as_T() -> None:
    t, m = place.strokes(SEED, "T", MS), place.strokes(SEED, "M", MS)
    assert Counter(r for _, f in t for r in f) == Counter(r for _, f in m for r in f)
    assert all(len(set(f)) == 4 for _, f in m)
    both = sum(min(f) <= 7 and max(f) >= 8 for _, f in m)
    assert both / len(m) > 0.7  # most of its strokes touch both places at once


def test_preference_is_positive_for_the_left_place_and_share_takes_loudness_out() -> None:
    rows, _ = place.trials(SEED, 0, 20)
    rng = np.random.default_rng(0)
    counts = rng.poisson(2.0, (len(rows), 6)).astype(float)
    counts[rows[:, 0] == 0, 0] += 5  # unit 0 fires more for the left place
    counts[rows[:, 0] == 1, 1] += 5  # unit 1 for the right
    pref = place.preference(counts, rows)
    assert pref[0] > 1 and pref[1] < -1 and (np.abs(pref[2:]) < 1).all()
    loud = counts * np.where(rows[:, 0] == 0, 3.0, 1.0)[:, None]  # the left is louder all over
    inner = np.arange(6)
    assert (place.preference(loud, rows)[2:] > 0.8).all()
    assert (np.abs(place.preference(place.shares(loud, inner), rows)[2:]) < 1).all()


def test_the_groups_are_named_by_the_place_they_prefer() -> None:
    pref = np.linspace(2, -2, 40)
    got = place.choose(pref, np.ones(40), np.arange(40), np.arange(40))
    assert list(got["left"]) == list(range(rear.GROUP))
    assert sorted(got["right"]) == list(range(40 - rear.GROUP, 40))
    assert len(got["control"]) == 2 * rear.GROUP and len(got["rest"]) == 40 - 4 * rear.GROUP


def test_the_drop_is_counted_per_silenced_group_and_place() -> None:
    rows = np.array([(0, 0, 0), (1, 0, 0)] * 10)
    half = np.full((4, 20, 3), 10, dtype=np.uint8)
    half[1, rows[:, 0] == 0] = 5  # silencing the left group halves the answer to the left
    drop = place.silenced_drop(half, rows, np.arange(3))
    assert drop["no_left__left"] == 0.5 and drop["no_left__right"] == 0.0
    assert drop["no_right__left"] == 0.0 and drop["no_control__right"] == 0.0


def test_nothing_is_judged_when_the_measure_is_not_sound() -> None:
    keys = [k for k, _, _ in place.PAIRS] + [
        "prefer_any_shuffled", "drop_own", "drop_other", "drop_own_minus_control"]  # fmt: skip
    rng = np.random.default_rng(3)

    def per(shuffled: float) -> dict:
        one = {k: 0.0 for k in keys}
        return {"today": {w: {s: {**{k: float(rng.normal()) for k in one},
                                  "prefer_any_shuffled": shuffled}
                              for s in range(6)} for w in place.WORLDS}}  # fmt: skip

    sound = place.judge(per(0.0))
    assert sound["judged"] and all(isinstance(v, bool) for v in sound["lines"]["today"].values())
    unsound = place.judge(per(5.0))
    lines = unsound["lines"]["today"]
    assert unsound["judged"] is False and lines["Q0_the_measure_is_sound"] is False
    assert all(v is None for k, v in lines.items() if not k.startswith("Q0_"))
    assert unsound["mean_low_high"]
