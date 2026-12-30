"""Checks for experiment 15 of spark-differentiation."""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from exp3 import events  # noqa: E402
from exp12 import GENERATIONS, LIVES, wiring  # noqa: E402
from exp15 import RULES, numbers  # noqa: E402
from field import Field  # noqa: E402
from run import ARMS  # noqa: E402


def test_the_numbers_find_who_is_used_and_for_what() -> None:
    t, s = 5, 2
    wobble = 1 + 0.01 * np.random.default_rng(3).standard_normal((t, s, 1, 1))
    raw = {}
    for rule in RULES:
        first = 0.2 if rule == "keep" else 0.1  # how much the field leans to the first part
        raw[f"meta_{rule}"] = np.ones((t, s, len(LIVES), 2))
        raw[f"use_{rule}"] = np.ones((t, s, len(LIVES)))
        for p, k in enumerate(GENERATIONS):
            own = 0.0 if (rule, k) == ("keep", "third") else 0.1
            whole = np.full((len(LIVES), 2), 200.0)
            lost = np.zeros((len(LIVES), 2))
            for i, life in enumerate(LIVES):
                whole[i, "LR".index(life[0])] *= 1 + first
                lost[i, "LR".index(life[p])] = own
            raw[f"wire_{k}_{rule}"] = np.full((t, s, len(LIVES), 2), 1 + own) * wobble
            raw[f"cut_{k}_{rule}"] = wobble * np.concatenate([whole, whole * (1 - lost)], 1)
    _, m = numbers(raw)
    assert abs(m["whole_third_fade"] - 0.05) < 1e-6 and abs(m["part3_third_fade"] - 0.1) < 1e-6
    assert m["whole_third_keep"] == 0 and m["trace1_fade_minus_keep"] < -0.03
    assert abs(m["trace2_keep"]) < 1e-9
    for k in ("U_the_third_is_used", "M_more_than_without_the_rule", "O_its_links_grow_more",
              "G1_the_elder_stay_with_their_part", "G2_the_young_stay_with_their_part",
              "G3_the_third_stay_with_their_part", "C1_the_first_part_is_lost_more"):  # fmt: skip
        assert m[f"line_{k}"], k
    assert not m["line_C2_the_elder_let_go"]


def test_a_count_fades_only_under_the_rule() -> None:
    w, _ = wiring(2301)
    use = {}
    for name, fade in (("plain", None), ("never", np.inf), ("fade", 1000.0)):
        arm = ARMS["both"] if fade is None else replace(ARMS["both"], use_fade_ms=fade)
        f = Field(w, 1, 20_000, arm)
        for place in events(2, "L", 5, 1)[:10]:
            f.poke(place)
            f.run(500)
        use[name] = [f.use(), f.state().w]
        f.use(np.full(f.m, 100.0))
        f.run(1000)
        use[name].append(f.use())
    assert all(np.array_equal(a, b) for a, b in zip(use["plain"], use["never"], strict=True))
    assert use["plain"][0].sum() > 0 and (use["plain"][2] >= 100).all()
    assert use["fade"][0].sum() < use["plain"][0].sum()
    assert np.quantile(use["fade"][2], 0.1) < 100 / np.e * 1.1
