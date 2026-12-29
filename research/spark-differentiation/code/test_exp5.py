"""Checks for experiment 5 of spark-differentiation."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from exp5 import (  # noqa: E402
    CASES,
    GROUPS,
    NEVER,
    PAIRS,
    PLACE,
    born,
    members,
    numbers,
    restore,
    store,
    wiring,
    without,
)
from field import Field  # noqa: E402
from lab import FROZEN  # noqa: E402
from run import ARMS  # noqa: E402

SIGN = {"L": 1.0, "R": -1.0}


def made_up(share: dict[str, tuple[float, float]]) -> dict[Any, Any]:
    """Lives in which each group keeps this much of the mark of the first and second experience."""
    rng, got = np.random.default_rng(1), {}
    for t in range(4):
        base = {g: rng.standard_normal((2, 60 if g == "old" else 8, 6)) for g in ("old", "elder")}
        for s in range(6):
            for case in CASES:
                for life in PLACE if case == "start" else ("LL", "LR", "RL", "RR"):
                    for g in GROUPS:
                        if case == "start" and g not in ("old", "elder"):
                            continue
                        own, mark = base["old" if g.startswith("old") else "elder"]
                        a, b = (1.0, 0.0) if case == "start" else share[g]
                        x = own + 0.3 * (a * SIGN[life[0]] + b * SIGN[life[-1]]) * mark
                        x = x + 0.05 * rng.standard_normal(x.shape)
                        got[case, t, s, life, g] = {
                            "first": x, "second": x, "late": np.zeros(0), "meta": [5.0, 0.3]}
                        if case != "start" and g in ("elder", "young"):
                            d = 10 * (a * SIGN[life[0]] + b * SIGN[life[-1]])
                            got[case, t, s, life, g]["cut"] = [100, 100, 80 - d, 80 + d, 0, 0, 0, 0]
    return got


def test_numbers_read_back_what_was_put_in(tmp_path):
    share = {"old": (0.5, 0.5), "old_none": (0.5, 0.5), "elder": (0.75, 0.25),
             "elder_none": (0.5, 0.5), "young": (0.0, 1.0)}  # fmt: skip
    got = made_up(share)
    m = numbers(got)[1]
    for g, (a, b) in share.items():
        assert m[f"first_decides_{g}_after_10"] == pytest.approx(a, abs=0.05)
        assert m[f"mark_in_first_{g}_after_10"] == pytest.approx(a, abs=0.08)
        assert m[f"mark_in_second_{g}_after_10"] == pytest.approx(b, abs=0.08)
    assert m["leans_second_young_after_10"] == pytest.approx(0.2)
    assert m["leans_first_young_after_10"] == pytest.approx(0)
    assert m["leans_first_elder_after_10"] == pytest.approx(0.15)
    store(tmp_path / "raw.npz", got)
    again = numbers(restore(tmp_path / "raw.npz"))[1]
    assert all(again[k] == pytest.approx(v, abs=1e-5) for k, v in m.items())


def test_twins_are_equal_at_birth_and_the_grid_is_the_old_one():
    w = wiring(281)
    g = members(w)
    assert len(g["elder"]) == len(g["young"]) == PAIRS
    for a, b in zip(g["elder"], g["young"], strict=True):
        for near, far in ((w.src, w.dst), (w.dst, w.src)):
            assert sorted(far[near == a]) == sorted(far[near == b])
            assert np.allclose(w.w[near == a], w.w[near == b])


def test_a_young_one_does_nothing_before_its_birth_and_starts_new():
    w = wiring(281)
    young = members(w)["young"]
    f = Field(w, 3, 60_000, ARMS["both"])
    f.mute(young)
    for _ in range(40):
        f.poke(range(5))
        assert f.run(500)[young].sum() == 0
    old = f.state()
    born(f, young, [])
    s, new = f.state(), np.isin(w.src, young) | np.isin(w.dst, young)
    assert np.array_equal(s.w[new], w.w[new])
    assert np.array_equal(s.w[~new], old.w[~new])
    assert np.array_equal(s.base[young], w.base[young])
    f.poke(range(5))
    assert f.run(5000)[young].sum() > 0


def test_a_unit_that_is_left_out_never_fires():
    w = wiring(281)
    elder = members(w)["elder"]
    f = Field(w, 3, 5000, FROZEN)  # the lab
    s = without(f.state(), elder)
    assert set(s.base[elder]) == {NEVER}
    f.load(s)
    f.poke(range(16))
    assert f.run(2000)[elder].sum() == 0
