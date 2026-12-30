"""Checks for experiment 12 of spark-differentiation."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import exp5  # noqa: E402
import lab  # noqa: E402
from exp12 import GENERATIONS, LOOKS, Raw, numbers, there, wiring  # noqa: E402
from field import Field  # noqa: E402
from run import ARMS, SETTLE_MS  # noqa: E402


def made_up(own: float, loss_by_third: float = 0.0, last: float = 0.0) -> Raw:
    """What is lost without a group: ``own`` on the side of the part it was born into, less by
    ``loss_by_third`` where a third generation is there, and ``last`` on the side of the last
    part, for every group alike."""
    t, s = 5, 2
    wobble = 1 + 0.01 * np.random.default_rng(3).standard_normal((t, s, 1, 1))
    raw: Raw = {}
    for look, (lives, groups) in LOOKS.items():
        raw[f"meta_{look}"] = np.ones((t, s, len(lives), 2))
        for p, k in enumerate(GENERATIONS[:groups]):
            lost = np.zeros((len(lives), 2))
            for i, life in enumerate(lives):
                less = loss_by_third if look == "three" and k != "third" else 0
                lost[i, "LR".index(life[p])] += own - less
                lost[i, "LR".index(life[-1])] += last
            raw[f"wire_{k}_{look}"] = np.ones((t, s, len(lives), 2))
            whole = np.broadcast_to([200.0, 150.0], (len(lives), 2))
            for c in ("", "all_"):
                raw[f"cut_{c}{k}_{look}"] = wobble * np.concatenate([whole, whole * (1 - lost)], 1)
    return raw


def test_the_third_generation_has_the_connections_of_the_first_two():
    old = exp5.wiring(2301)
    w, g = wiring(2301)
    assert sorted(np.concatenate([g[k] for k in (*GENERATIONS, "never")])) == list(
        range(w.n_grid, w.n)
    )

    def of(net, u):
        return (sorted(net.src[net.dst == u]), sorted(net.dst[net.src == u]),
                sorted(net.w[(net.src == u) | (net.dst == u)]))  # fmt: skip

    for k in (*GENERATIONS, "never"):
        for i, u in enumerate(g[k]):
            assert of(w, u) == of(old, old.n_grid + 2 * i)


def test_those_who_are_not_born_are_silent_in_the_lab():
    w, g = wiring(2301)
    f = Field(w, 1, SETTLE_MS, ARMS["both"])
    f.run(200)
    for born in (("elder", "young"), GENERATIONS):
        fired = lab._answer(lab._lab(w, there(f.state(), g, born), 5), "left")[0]
        for k in (*GENERATIONS, "never"):
            assert (fired[g[k]].sum() > 0) == (k in born)


def test_each_generation_with_its_own_part_passes():
    m = numbers(made_up(0.2, 0.05))[1]
    for p, k in enumerate(GENERATIONS, 1):
        assert m[f"part{p}_{k}_three"] == pytest.approx(0.2 - 0.05 * (k != "third"))
        for q in range(1, 4):
            if q != p:
                assert m[f"part{q}_{k}_three"] == pytest.approx(0, abs=1e-9)
    met = {k for k, v in m.items() if k.startswith("line_") and v}
    assert {k for k in m if k.startswith("line_")} - met == {
        "line_N_but_less_than_the_young",
        "line_N_all_but_less_than_the_young",
    }
    assert m["part1_elder_three_minus_two"] == pytest.approx(-0.05)


def test_following_only_the_last_part_does_not_pass():
    m = numbers(made_up(0.0, last=0.2))[1]
    assert not m["line_G1_elder_stay_with_their_part"]
    assert not m["line_G2_young_stay_with_their_part"]
    assert m["line_G3_third_stay_with_their_part"]
    assert not m["line_D3_third_more_than_elder"]
    assert not m["line_C1_the_third_takes_from_the_elder"]
