"""Checks for the recount of the roles: who is hushed, and where the new roles go."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import hushed  # noqa: E402
from supply import N, State, wiring  # noqa: E402


def test_only_units_without_links_beyond_the_grid_are_hushed() -> None:
    w = wiring(41)
    weights, base = w.w.copy(), w.base.copy()
    gone = [w.n_grid + 1, w.n_grid + 4]
    weights[np.isin(w.src, [*gone, 20]) | np.isin(w.dst, [*gone, 20])] = 0.0
    got = hushed.hush(w, State(weights, base, np.full(w.n, 18.0)))
    assert np.flatnonzero(got.base == hushed.NEVER).tolist() == gone  # not unit 20 of the grid
    rest = np.setdiff1d(np.arange(w.n), gone)
    assert np.array_equal(got.base[rest], w.base[rest])
    assert np.array_equal(base, w.base)  # the given state is left alone


def test_the_kept_roles_give_the_kept_numbers() -> None:
    """Experiment 3 keeps sums, not single lives: putting the kept roles back changes nothing."""
    raw, z = hushed.kept("exp3"), np.load(hushed.RESULTS / "exp3" / "lives.npz")
    raw["wirings"] = raw["wirings"][:1]
    t = raw["wirings"][0]
    new = {(t, s, a): z[f"{t}|{a}|roles"][k]
           for a in hushed.ARMS["exp3"] for k, s in enumerate(raw["seeds"])}  # fmt: skip
    before = dict(raw["marks"])
    hushed.put("exp3", raw, new)
    for (top, arm, kind), v in raw["marks"].items():
        if top == t:
            assert v == pytest.approx(before[t, arm, kind], rel=2e-3, abs=2e-4), (arm, kind)


def test_only_the_roles_are_replaced() -> None:
    raw = hushed.kept("exp6")
    t, s = raw["wirings"][0], raw["seeds"][0]
    x, y, at, far = raw["lives"][t, s, "noticed"]
    hushed.put("exp6", raw, {(t, s, "noticed"): np.zeros_like(y)})
    now = raw["lives"][t, s, "noticed"]
    assert (
        now[0] is x
        and now[2] is at
        and now[3] is far
        and not now[1].any()
        and now[1].shape[-1] == N
    )
