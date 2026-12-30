"""Checks for experiment 16 of spark-differentiation."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import exp15  # noqa: E402
from exp12 import GENERATIONS, LIVES  # noqa: E402
from exp16 import RULES, numbers  # noqa: E402


def made(lean: dict[str, float], third: dict[str, float]) -> dict[str, np.ndarray]:
    """Fields that lean to the first part by ``lean`` and use the third generation by ``third``."""
    t, s = 6, 2
    wobble = 1 + 0.01 * np.random.default_rng(3).standard_normal((t, s, 1, 1))
    raw = {}
    for rule in RULES:
        raw[f"meta_{rule}"] = np.ones((t, s, len(LIVES), 2))
        raw[f"use_{rule}"] = np.ones((t, s, len(LIVES)))
        for p, k in enumerate(GENERATIONS):
            own = third[rule] if k == "third" else 0.1
            whole, lost = np.full((len(LIVES), 2), 200.0), np.zeros((len(LIVES), 2))
            for i, life in enumerate(LIVES):
                whole[i, "LR".index(life[0])] *= 1 + lean[rule]
                lost[i, "LR".index(life[p])] = own
            raw[f"wire_{k}_{rule}"] = np.full((t, s, len(LIVES), 2), 1 + own) * wobble
            raw[f"cut_{k}_{rule}"] = wobble * np.concatenate([whole, whole * (1 - lost)], 1)
    return raw


def test_the_lines_tell_the_speeds_apart(monkeypatch) -> None:
    monkeypatch.setattr(exp15, "RULES", exp15.RULES)  # put back afterwards
    lean = {"keep": 0.4, "fade3": 0.1, "fade10": 0.3}
    _, m = numbers(made(lean, {"keep": 0.0, "fade3": 0.1, "fade10": 0.05}))
    assert m["line_U_fade10_the_third_is_used"] and m["line_M_fade10_more_than_without"]
    assert m["line_K_more_of_the_first_stays"] and m["line_C1_fade3_the_first_part_is_lost_more"]
    assert abs(m["whole_third_fade10"] - 0.025) < 1e-6 and m["whole_third_fade10_minus_fade3"] < 0
    _, m = numbers(made(dict.fromkeys(RULES, 0.2), {"keep": 0.1, "fade3": 0.1, "fade10": 0.0}))
    assert not m["line_K_more_of_the_first_stays"] and not m["line_U_fade10_the_third_is_used"]
    assert not m["line_M_fade3_more_than_without"] and m["line_U_fade3_the_third_is_used"]
