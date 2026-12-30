"""Checks for experiment 4 of early-experience: made-up lives with a known answer."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from supply import (  # noqa: E402
    ARM_NAMES,
    LIVES,
    ONE,
    PER_BIRTH,
    PLACES,
    SHORT,
    N,
    State,
    born,
    groups,
    left_minus_right,
    life,
    lives_of,
    load,
    numbers,
    place_of,
    save,
    wiring,
)

UNITS = 130


def made_up(leaves: dict[str, list[float]]) -> dict[str, Any]:
    """Every life's links: noise and, on links of its own kind, what each experience leaves."""
    rng = np.random.default_rng(5)
    raw: dict[str, Any] = {"wirings": [41, 52], "seeds": [1, 2, 3], "lives": {}}
    for t in raw["wirings"]:
        place = place_of(wiring(t))
        carrier = rng.choice([-1.0, 1.0], (4, len(place))) * (place == 0)
        in_role = rng.choice([-1.0, 1.0], (4, UNITS, N))
        for s in raw["seeds"]:
            for arm in ("one", *ARM_NAMES):
                rows = lives_of(arm)
                much = np.sqrt(np.array(leaves[arm])[: rows.shape[1]])
                sign = np.where(rows == 0, 0.5, -0.5) * much
                x = np.einsum("lk,ki->li", sign, carrier[: rows.shape[1]])
                y = np.einsum("lk,kun->lun", sign, in_role[: rows.shape[1]])
                raw["lives"][t, s, arm] = (x + rng.normal(0, 0.01, x.shape),
                                           y + rng.normal(0, 0.01, y.shape))  # fmt: skip
    return raw


def test_the_made_up_lives_come_back_and_the_lines_follow(tmp_path: Path) -> None:
    leaves = {"one": [1.0], "none": [0.9, 0.01, 0.01, 0.01], "once": [0.8, 0.6, 0.02, 0.02],
              "steady": [0.85, 0.2, 0.2, 0.3], "steady_guarded": [0.5, 0.2, 0.05, 0.3],
              "short": [0.9, 0.4]}  # fmt: skip
    raw = made_up(leaves)
    m = numbers(raw)[1]
    for a in ARM_NAMES:
        for k, v in enumerate(leaves[a]):
            assert m[f"links_{a}_{k + 1}"] == pytest.approx(v, abs=0.02)
            assert m[f"roles_{a}_{k + 1}"] == pytest.approx(v, abs=0.02)
    assert m["links_last_over_short"] == pytest.approx(0.75, abs=0.05)
    got = {k[5:] for k, v in m.items() if k.startswith("line_") and v}
    assert got == {"0_closed_without_births", "1_birth_in_time_counts_steady",
                   "1_birth_in_time_counts_steady_guarded", "2_every_one_stays_steady",
                   "3_does_not_narrow", "3b_narrows", "4_first_kept_steady", "4b_first_lost_steady",
                   "4b_first_lost_steady_guarded", "6_later_ones_show_in_roles_steady",
                   "6_later_ones_show_in_roles_steady_guarded",
                   "5_goes_on_taking_and_keeps"}  # fmt: skip
    save(tmp_path / "lives.npz", raw)
    again = numbers(load(tmp_path / "lives.npz"))[1]
    assert all(again[k] == pytest.approx(m[k]) for k in m)


def test_every_experience_is_told_apart_from_the_others() -> None:
    for rows in (ONE, SHORT, LIVES):
        x = np.where(rows == 0, 1.0, 0.0)
        assert np.allclose(left_minus_right(rows, x), np.eye(rows.shape[1]))


class Still:
    """A field that only holds what it is given."""

    def __init__(self, w: Any) -> None:
        self.net, self._use, self.silent = w, np.full(len(w.w), 3.0), None
        gone = (w.src >= w.n_grid) | (w.dst >= w.n_grid)
        self._s = State(np.where(gone, 0.0, w.w), w.base.copy(), np.full(w.n, 9.0))

    def state(self) -> Any:
        return self._s

    def use(self, new: Any = None) -> Any:
        if new is not None:
            self._use = new
        return self._use.copy()

    def load(self, s: Any) -> None:
        self._s = s

    def mute(self, units: Any) -> None:
        self.silent = units


def test_units_are_born_in_their_turn() -> None:
    w = wiring(41)
    g = groups(w)
    assert [len(x) for x in g] == [PER_BIRTH] * (PLACES - 1)
    for guarded in (False, True):
        f = Still(w)
        born(f, g[0], np.zeros(0, dtype=int), guarded)
        assert set(f.silent) == set(g[1]) | set(g[2])
        assert f.state().w[np.isin(w.dst, g[0])].min() > 0
        assert f.state().w[np.isin(w.dst, g[1]) & ~np.isin(w.src, g[0])].max() == 0
        out = np.isin(w.src, g[0]) & (w.dst < w.n_grid)
        assert np.allclose(f.use()[out], 3.0 if guarded else 0.0)
        born(f, g[1], g[0], guarded)
        assert set(f.silent) == set(g[2])


def test_a_life_without_births_leaves_newborns_nothing() -> None:
    w = wiring(41)
    new = place_of(w) > 0
    x, y = life(w, "none", 1, (0, 1))
    assert x[new].max() == 0 and x[~new].max() > 0 and y.shape == (UNITS, N)
    x, _ = life(w, "steady", 1, (0, 1))
    assert x[place_of(w) == 1].max() > 0 == x[place_of(w) == 2].max()
