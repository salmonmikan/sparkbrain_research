"""Checks for experiment 11 of early-experience: the poke without learning, what is told."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import again  # noqa: E402
from again import AT, LIVES, poked, told  # noqa: E402
from keep import SEATS, wiring  # noqa: E402
from lab import FROZEN, LEFT, RIGHT  # noqa: E402
from many import L, Long  # noqa: E402


def test_the_poke_changes_nothing_and_is_the_same_twice(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(again, "LAB", again.LAB[:2])
    assert not FROZEN.wire and not FROZEN.threshold
    w = wiring(41)
    state = Long(w, 1, "oldest", 41, np.zeros(0, dtype=int)).f.state()
    before = state.w.copy()
    none = np.zeros(0, dtype=int)
    a, b = poked(w, state, none), poked(w, state, none)
    assert np.array_equal(a, b) and np.array_equal(state.w, before)
    assert a[:, list(LEFT)].sum() > 0 > a[:, list(RIGHT)].sum()
    unit = int(np.argmax(np.abs(np.where(np.arange(w.n) < 16, 0, a.sum(0)))))
    assert (poked(w, state, none, (unit,))[:, unit] == 0).all()


def test_who_is_not_born_never_fires(monkeypatch: pytest.MonkeyPatch) -> None:
    w = wiring(41)
    state = Long(w, 1, "oldest", 41, np.zeros(0, dtype=int)).f.state()
    state.base[w.n_grid :] = -1.0  # who may fire does so with every bit of noise
    runs: list[tuple[int, np.ndarray]] = []
    run = again.Field.run
    monkeypatch.setattr(
        again.Field, "run", lambda f, ms: runs.append((ms, run(f, ms))) or runs[-1][1]
    )
    poked(w, state, w.n_grid + np.arange(5), (3, w.n_grid + 2))
    before = sum(out for ms, out in runs if ms == again.SETTLE)
    after = sum(out for ms, out in runs if ms != again.SETTLE)
    assert np.flatnonzero(before[w.n_grid :]).tolist() == [0, 1, 2, 3, 4]
    assert np.flatnonzero(after[w.n_grid :]).tolist() == [0, 1, 3, 4]
    assert after[3] == 0 < after[list(LEFT)].sum()


def test_told_is_for_the_own_side() -> None:
    w = wiring(41)
    born = np.full((2, SEATS), 7)
    fires, rest = np.zeros((2, SEATS)), np.zeros((2, 2, w.n))
    born[:, :3], born[:, 3:5] = AT[0], AT[1]
    hears = np.unique(w.dst[np.isin(w.src, w.n_grid + np.arange(3))])
    for n, life in enumerate(LIVES):
        side = 1 if life[AT[0]] == L else -1
        fires[n, :3], fires[n, 3:5], fires[n, 5:] = 2 * side, -4 * side, side
        rest[n, 0, hears[0]] = side
        rest[n, 0, np.setdiff1d(np.arange(16, w.n_grid), hears)[0]] = 2 * side
    got = told(w, born, fires, rest)
    assert got[0].tolist() == [3, 6, -8 + 7, 9, 3, 1]
    assert got[1].tolist() == [2, 8, -6 - 7, 10, 0, 0]
    fires[1] *= -1  # a unit that always leans to the left has no side of its own
    assert told(w, born, fires, rest)[0, 1] == 0


def test_parts_of_other_rules_are_refused(tmp_path: Path) -> None:
    lives = {(1, 2, a): (np.zeros(3),) for a in ("oldest", "oldest_0", "tag", "tag_0")}
    again.save(tmp_path / "1_2.npz", {"wirings": [1], "seeds": [2], "lives": lives})
    assert set(again.experiment([1], [2], ["oldest", "tag"], 1, tmp_path)["lives"]) == set(lives)
    with pytest.raises(ValueError, match="other rules"):
        again.experiment([1], [2], ["oldest", "lot"], 1, tmp_path)
