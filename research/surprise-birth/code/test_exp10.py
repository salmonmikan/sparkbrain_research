"""Hand-run checks: python -m pytest research/surprise-birth/code/test_exp10.py"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent)]

import exp10  # noqa: E402
import long  # noqa: E402
from exp3 import ARMS  # noqa: E402
from run import RULES  # noqa: E402
from spaced import Spaced, Stay  # noqa: E402


def test_same_world_is_experiment_3s_life() -> None:
    """Stimulus for stimulus and Spark for Spark."""

    def make(seed: int, birth: Any, *rest: Any) -> Spaced:
        return Spaced(seed, birth, ARMS["reuse"][1], *rest)

    a, old, new = long.through(5, ARMS["reuse"][0], RULES["slow"], 41, 2, make)
    b, sets, fresh = exp10.through(5, Stay(), 0, 41, 2)
    assert (sets, fresh) == ([old], new)
    assert [(s.t, s.died) for s in a.sparks] == [(s.t, s.died) for s in b.sparks]
    assert a.alive == b.alive
    assert np.array_equal(a.g.state()["w"], b.g.state()["w"])


def test_the_regulars_change() -> None:
    life, sets, new = exp10.through(5, Stay(), 1, 41, 3)
    assert len(sets) == 3 and len({p for s in sets for p in s}) == 9
    for s in life.sparks:
        if s.label.startswith("set"):
            n = int(s.label[3])
            assert 3000 + n * 60_000 <= s.t < 3000 + (n + 1) * 60_000
    # the newcomers don't depend on whether the regulars change
    assert new == exp10.through(5, Stay(), 0, 41, 3)[2]


def row(seed: int, rule: str, alive: list[float], told: list[float]) -> dict[str, Any]:
    births = [[0, "set0_1", None], [0, "set2_0", None], [5, "new3", None], [6, "new4", 9]]
    return {
        "seed": seed, "rule": rule, "world": "turn", "told": told, "last": 1.0, "gone": 0.5,
        "alive": alive, "births": births, "max_hz": 20.0,
    }  # fmt: skip


def test_count_by_hand() -> None:
    quarter = [[4.0] * 30, [10.0] * 30, [11.0] * 30]
    rows = [
        row(s, r, sum([*quarter, [last] * 30], []), [1.0, 0.75, 0.5])
        for s in (2, 1)
        for r, last in (("today", 10.0), ("both", 15.0))
    ]
    s = exp10.count(rows)
    assert s["grows"]["today_turn"] == [1.0] * 3 and s["grows"]["both_turn"] == [1.5] * 3
    assert s["alive"]["both/today_turn"] == [1.5] * 3
    assert s["ago20"]["both_turn"][0] == 0.75 and s["ago40"]["both_turn"][0] == 0.5
    assert s["ago"]["both_turn"][0] == 0.625
    assert [s[f"sparks_{k}"]["both_turn"][0] for k in exp10.KINDS] == [1, 1, 1]


def test_a_last_turn_cut_short() -> None:
    assert len(exp10.through(5, Stay(), 2, 41, 3)[1]) == 2
    assert len(exp10.through(5, Stay(), 2, 41, 4)[1]) == 2
