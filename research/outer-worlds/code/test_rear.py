"""Checks of rear.py that need no field: the worlds, the choice of groups, the arithmetic."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import pilot  # noqa: E402
import rear  # noqa: E402


def test_worlds_touch_the_same_receptors_at_the_same_times() -> None:
    made = {w: rear.strokes(5, w) for w in rear.WORLDS}
    assert made["N"] == []
    for w in "RLS":
        assert [t for t, _ in made[w]] == [t for t, _ in made["B"]]
        assert [sorted(o) for _, o in made[w]] == [sorted(o) for _, o in made["B"]]


def test_worlds_differ_in_direction_only() -> None:
    def share(w: str) -> float:
        return float(np.mean([o == sorted(o) for _, o in rear.strokes(5, w)]))

    assert abs(share("R") - 0.9) < 0.04 and abs(share("L") - 0.1) < 0.04
    assert abs(share("B") - 0.5) < 0.05
    orders = [tuple(int(v) - min(o) for v in o) for _, o in rear.strokes(5, "S")]
    assert len(set(orders)) == 24


def test_both_halves_draw_every_trial_equally() -> None:
    for half in (0, 1):
        rows, rests = rear.trials(3, half, 4)
        assert len(rows) == 2 * len(pilot.PLACES) * 4 == len(rests)
        assert all(((rows[:, 0] == g) & (rows[:, 1] == p)).sum() == 4
                   for g in (0, 1) for p in pilot.PLACES)  # fmt: skip
    assert not np.array_equal(rear.trials(3, 0, 4)[0], rear.trials(3, 1, 4)[0])


def made_up(rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    rows, _ = rear.trials(1, 0, 20)
    counts = rng.poisson(3.0, (len(rows), 80)).astype(float)
    counts[rows[:, 0] == 0, 5] += 4  # unit 5 fires more after rightward strokes
    counts[rows[:, 0] == 1, 9] += 4  # unit 9 after leftward ones
    return counts, rows


def test_preference_has_the_sign_of_the_direction() -> None:
    counts, rows = made_up(np.random.default_rng(0))
    pref = rear.preference(counts, rows)
    assert pref[5] > 1 and pref[9] < -1
    assert np.abs(np.delete(pref, [5, 9])).max() < 0.5


def test_groups_do_not_overlap() -> None:
    counts, rows = made_up(np.random.default_rng(1))
    inner = np.arange(4, 80)
    pool = inner[inner % 4 != 0]  # as if every fourth unit were inhibitory
    sets = rear.groups(rear.preference(counts, rows), counts.mean(0), inner, pool)
    assert sets["right"][0] == 5 and sets["left"][0] == 9
    every = np.concatenate(list(sets.values()))
    assert sorted(every) == sorted(inner) and len(sets["control"]) == 2 * rear.GROUP
    chosen = np.concatenate([sets[k] for k in ("right", "left", "control")])
    assert np.all(chosen % 4 != 0)


def test_silenced_drop_is_a_share_of_the_whole_answer() -> None:
    rows = np.array([(0, 3), (1, 3)] * 5, dtype=np.int16)
    half_b = np.full((4, 10, 6), 2, dtype=np.uint8)
    half_b[1, rows[:, 0] == 0] = 1  # silencing the rightward group halves rightward answers
    drop = rear.silenced_drop(half_b, rows, np.arange(6))
    assert drop["no_right__right"] == 0.5 and drop["no_right__left"] == 0.0
    assert drop["no_left__left"] == 0.0 and drop["no_control__right"] == 0.0
