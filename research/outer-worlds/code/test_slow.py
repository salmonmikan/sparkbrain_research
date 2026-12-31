"""Checks of slow.py that need no field."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import slow  # noqa: E402


def test_worlds_share_places_and_times_at_every_step() -> None:
    for step in (25, 60):
        made = {w: slow.strokes(7, w, step, 200) for w in slow.WORLDS}
        assert made["N"][0] == [] and len({life for _, life in made.values()}) == 1
        for w in "LS":
            assert [t for t, _ in made[w][0]] == [t for t, _ in made["R"][0]]
            assert [sorted(o) for _, o in made[w][0]] == [sorted(o) for _, o in made["R"][0]]
        gaps = np.diff([t for t, _ in made["R"][0]]) - 3 * step
        assert gaps.min() >= slow.PAUSE_MS[0] and gaps.max() <= slow.PAUSE_MS[1]


def test_r_and_l_differ_in_direction_only() -> None:
    def share(w: str) -> float:
        return float(np.mean([o == sorted(o) for _, o in slow.strokes(7, w, 25, 600)[0]]))

    assert abs(share("R") - 0.9) < 0.04 and abs(share("L") - 0.1) < 0.04


def test_link_lean_compares_rightward_with_leftward() -> None:
    born = np.array([1.0, 1.0, 1.0, -1.0, 1.0])
    now = np.array([2.0, 1.0, 0.5, -9.0, 7.0])
    step_x = np.array([1.0, 2.0, -1.0, 1.0, 0.0])
    got = slow.link_lean(now, born, step_x)
    assert got["links_right"] == 1.5 and got["links_left"] == 0.5
    assert got["links_right_minus_left"] == 1.0


def test_spread_is_positive_when_the_right_side_fires_more() -> None:
    x = np.tile(np.arange(16.0), 2)
    inner = np.arange(16, 32)
    touches = np.array([5, 5, 9, 9], dtype=np.int16)
    fired = np.zeros((4, 32), dtype=np.uint8)
    fired[:2, 16 + 6] = 3  # right of column 5
    fired[2:, 16 + 10] = 3  # right of column 9
    assert slow.spread(fired, touches, x, inner) == 1.0
    mirrored = np.zeros_like(fired)
    mirrored[:2, 16 + 4] = 3  # left of column 5
    mirrored[2:, 16 + 8] = 3  # left of column 9
    assert slow.spread(mirrored, touches, x, inner) == -1.0
