"""Checks for experiment 5 of early-experience: the births, and made-up lives."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import supply  # noqa: E402
from regular import (  # noqa: E402
    BORN,
    LIVES,
    LONG,
    MOMENTS,
    ONE,
    PAUSE,
    TURN,
    N,
    births,
    life,
    moments,
    numbers,
    wiring,
)


def test_births_come_at_one_distance_and_not_with_the_experiences() -> None:
    firsts = []
    for t in range(41, 61):
        at = np.sort(births(t, "regular"))
        assert at[0] >= LONG and at[-1] < 3 * TURN + LONG
        assert set(np.diff(at)) <= {53, 54}
        firsts.append(at[0])
    assert np.ptp(firsts) > 30  # the phase differs between wirings
    assert births(41, "regular").tolist() != np.sort(births(41, "regular")).tolist()
    assert births(41, "steady").tolist() == [TURN] * 6 + [2 * TURN] * 6 + [3 * TURN] * 6


def test_the_steady_life_is_the_one_of_experiment_4() -> None:
    w = wiring(41)
    for arm in ("none", "steady"):
        x, y = life(w, arm, births(41, arm), 3, (0, 1))
        a, b = supply.life(w, arm, 3, (0, 1))
        assert np.array_equal(x, a) and np.array_equal(y, b)


def test_what_a_unit_keeps_is_counted_at_its_moment_of_birth() -> None:
    at = births(41, "regular")
    links = np.zeros((4, 1 + BORN))
    for u, a in enumerate(at):
        turn = 1 + (a >= TURN + LONG) + (a >= 2 * TURN + LONG)
        links[turn, 1 + u] = 10.0  # the one it was born into or right before
        if turn < 3:
            links[turn + 1, 1 + u] = 1.0
    got = moments(41, links)
    assert got[:, 0].sum() == BORN and np.allclose(got[:, 1], 10 * got[:, 0])
    assert got[:, 2].sum() == 12 and np.allclose(got[:, 3], got[:, 2])
    into = (at - LONG) % TURN
    assert got[0, 0] == (into < PAUSE).sum()  # before the experience begins


def test_made_up_lives_come_back() -> None:
    rng = np.random.default_rng(5)
    raw: dict[str, Any] = {"wirings": [41, 52], "seeds": [1, 2, 3], "lives": {}}
    leaves = {"one": [1.0], "none": [0.9, 0.01, 0.01, 0.01], "steady": [0.9, 0.4, 0.4, 0.4],
              "regular": [0.8, 0.3, 0.3, 0.3]}  # fmt: skip
    for t in raw["wirings"]:
        w = wiring(t)
        into = w.dst[w.in_idx] - w.n_grid
        sign, in_role = rng.choice([-1.0, 1.0], (4, len(into))), rng.choice([-1, 1], (4, 130, N))
        old = into < 0
        for s in raw["seeds"]:
            for arm, much in leaves.items():
                rows = ONE if arm == "one" else LIVES
                n = rows.shape[1]
                here = np.repeat(old[None], n, 0).astype(float)
                if arm in ("steady", "regular"):  # the newborns of its turn hold the experience
                    turn = np.maximum(births(t, arm) - LONG, 0) // TURN + 1
                    for k in range(1, n):
                        here[k] = np.isin(into, np.flatnonzero(turn == k)) * np.sqrt(
                            old.sum() / np.isin(into, np.flatnonzero(turn == k)).sum())  # fmt: skip
                way = np.where(rows == 0, 0.5, -0.5) * np.sqrt(much)
                x = np.einsum("lk,ki->li", way, sign[:n] * here)
                y = np.einsum("lk,kun->lun", way, in_role[:n])
                raw["lives"][t, s, arm] = (x + rng.normal(0, 0.01, x.shape),
                                           y + rng.normal(0, 0.01, y.shape))  # fmt: skip
    m = numbers(raw)[1]
    for a in ("none", "steady", "regular"):
        for k, v in enumerate(leaves[a]):
            assert m[f"links_{a}_{k + 1}"] == pytest.approx(v, abs=0.02)
    assert m["links_regular_over_steady"] == pytest.approx(0.75, abs=0.03)
    for name in MOMENTS:  # every unit keeps as much of its own, and nothing of the next
        assert m[f"own_{name}"] == pytest.approx(0.75, abs=0.05)
        assert m[f"next_{name}"] == pytest.approx(0.0, abs=0.05)
    got = {k[5:] for k, v in m.items() if k.startswith("line_") and v}
    assert {"0_closed_without_births", "1_every_one_stays", "2_at_least_half_of_steady",
            "2b_less_than_steady", "3_first_kept", "3b_first_lost",
            "4_later_ones_show_in_roles", "6_born_late_is_not_too_late"} <= got  # fmt: skip
    assert "5_born_in_the_pause_takes_less" not in got
