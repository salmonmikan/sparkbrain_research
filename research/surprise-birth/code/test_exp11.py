"""Hand-run checks: python -m pytest research/surprise-birth/code/test_exp11.py"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path[:0] = [str(Path(__file__).resolve().parent)]

import exp11  # noqa: E402


def row(seed: int, last: float) -> dict[str, Any]:
    """Two hours of 25 minutes a set: five sets, the last one cut short."""
    births = [[0, "set0_1", 9], [0, "set3_0", None], [1, "set3_2", None], [5, "new3", None]]
    births += [[6, "set4_0", None], [7, "set4_1", None], [8, "set4_2", None]]
    return {
        "seed": seed, "rule": "both", "turn": 25, "minutes": 120,
        "told": [1.0, 0.75, 0.5, 0.25, 0.0], "last": 1.0,
        "alive": [4.0] * 60 + [10.0] * 30 + [last] * 30, "births": births, "max_hz": 20.0,
    }  # fmt: skip


def test_count_by_hand() -> None:
    s = exp11.count([row(2, 15.0), row(1, 15.0)])
    name = "both_25"
    assert s["settles"][name] == [1.5] * 3 and s["alive"][name] == [15.0] * 3
    assert s["before"][name] == [2.0] * 3
    assert s["within"][name] == [0.75] * 3  # only the set that stopped 20 minutes ago
    assert s["beyond"][name] == [0.125] * 3  # 70 and 95 minutes ago
    assert s["fades"][name] == [0.625] * 3
    assert s["stayed"][name] == [1.0, 0.667, 0.0, 0.0, 0.0]


def test_a_last_set_cut_short() -> None:
    assert exp11.since(125, 20, 7).tolist() == [0, 5, 25, 45, 65, 85, 105]
    assert exp11.since(120, 5, 24).tolist() == list(range(0, 120, 5))
