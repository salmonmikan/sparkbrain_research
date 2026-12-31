"""Checks of pilot.py, run by hand: python -m pytest research/outer-worlds/code/test_pilot.py"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import pilot  # noqa: E402


def test_both_groups_end_in_the_same_touch_and_differ_only_before() -> None:
    for task in pilot.TASKS:
        for place in pilot.PLACES:
            a, b = (pilot.pattern(task, g, place) for g in (0, 1))
            assert len(a) == len(b)
            end = max(t for t, _, _ in a)
            assert end == max(t for t, _, _ in b)
            assert sorted(x for x in a if x[0] == end) == sorted(x for x in b if x[0] == end)
            assert sorted(a) != sorted(b)
            assert all(0 <= r < 16 for _, r, _ in a + b)
            assert sum(c for _, _, c in a) == sum(c for _, _, c in b)


def test_rhythm_order_has_the_same_last_interval_and_the_same_intervals() -> None:
    for speed in pilot.INTERVALS:
        gaps = []
        for g in (0, 1):
            times = sorted({t for t, _, _ in pilot.pattern(f"rhythm_order_{speed}", g, 5)})
            gaps.append(list(np.diff(times)))
        assert gaps[0][-1] == gaps[1][-1]
        assert sorted(gaps[0]) == sorted(gaps[1])
        assert gaps[0] != gaps[1]


def test_rhythm_touches_the_same_three_receptors_every_time() -> None:
    touches = pilot.pattern("rhythm_last_slow", 1, 7)
    assert {r for _, r, _ in touches} == {6, 7, 8}


def test_direction_ends_at_the_place_from_either_side() -> None:
    right, left = (pilot.pattern("direction", g, 6) for g in (0, 1))
    assert [r for _, r, _ in right] == [3, 4, 5, 6]
    assert [r for _, r, _ in left] == [9, 8, 7, 6]


def test_every_trial_is_drawn_the_same_number_of_times() -> None:
    rows, rests = pilot.schedule(1, 3)
    assert len(rows) == len(pilot.TASKS) * 2 * len(pilot.PLACES) * 3
    _, counts = np.unique(rows, axis=0, return_counts=True)
    assert set(counts) == {3}
    assert rests.min() >= pilot.REST_MS[0] and rests.max() <= pilot.REST_MS[1]


def _made_up(rng: np.random.Generator, signal: float) -> tuple[np.ndarray, ...]:
    place = np.repeat(pilot.PLACES, 200)
    y = np.tile(np.repeat([0, 1], 100), len(pilot.PLACES))
    x = rng.poisson(2.0, (len(y), 112)).astype(float)
    x[:, 0] += signal * y  # one unit tells the group at every place, 3 sd apart
    return x, y, place


def test_the_readout_finds_what_is_there_and_nothing_else() -> None:
    rng = np.random.default_rng(0)
    x, y, place = _made_up(rng, 8.0)
    far = [pilot.PLACES[:5], pilot.PLACES[5:]]
    assert pilot.within(x, y, place, rng) > 0.9
    assert pilot.across(x, y, place, far) > 0.9
    assert abs(pilot.within(x, y, place, rng, shuffle=True) - 0.5) < 0.1
    x, y, place = _made_up(rng, 0.0)
    assert abs(pilot.within(x, y, place, rng) - 0.5) < 0.1
    assert abs(pilot.across(x, y, place, far) - 0.5) < 0.1


def test_silence_reads_as_chance() -> None:
    y = np.repeat([0, 1], 30)
    x = np.zeros((60, 112))
    assert pilot.readout(x[::2], y[::2], x[1::2], y[1::2]) == 0.5


def test_raw_paths_follow_the_output_folder() -> None:
    top = Path(pilot.__file__).resolve().parents[3]
    inside = top / "research/outer-worlds/results/replications/run1/raw/seed_1.npz"
    assert pilot.kept([str(inside)]) == [
        "research/outer-worlds/results/replications/run1/raw/seed_1.npz"
    ]
    assert pilot.kept(["/tmp/elsewhere/raw/seed_1.npz"]) == ["/tmp/elsewhere/raw/seed_1.npz"]
