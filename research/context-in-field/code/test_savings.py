"""Hand-run checks: python -m pytest research/context-in-field/code/test_savings.py"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import savings  # noqa: E402

SEED = 9


def rows(parts: tuple[int, int, int], *arms: str) -> list[dict[str, Any]]:
    savings.PLANS["tiny"] = savings.Plan(parts, arms)
    try:
        return savings.job((SEED, arms, "tiny"))
    finally:
        del savings.PLANS["tiny"]


def test_the_new_scene_was_never_there_and_all_else_is_the_same() -> None:
    back, new = rows((10, 8, 12), "back", "back_new")
    assert back["where"] == new["where"]
    turn = [t["seen"] for t in back["tests"]].index(-1)
    assert back["tests"][turn]["rings"][0] >= 0
    assert new["tests"][turn]["rings"][0] < 0
    first = [b for b in new["births"] if b[1][0] == "X"]
    assert all(b[0] > back["births"][0][0] for b in first)
    assert new["left"] == []


def test_every_arm_can_be_read() -> None:
    for row in rows((6, 4, 16), *savings.ARMS):
        q = savings.quantities(row)
        assert 0 <= q["early"] <= 1
        assert q["same_seat"] in (0.0, 1.0)
        assert q["left"] == 0 or not row["arm"].endswith("_new")


def test_a_muted_unit_is_silent_only_in_the_copy() -> None:
    from scene import GAP, TAP, stimuli

    pairs, scenes = stimuli(SEED, 4, True)
    life = savings.Mute(SEED, savings.ARMS["back"].shape, 200000, SEED)
    life.run(3000)
    for _ in range(4):
        for tap in range(3):
            life.run((TAP - 2) * (tap > 0))
            life.touch(scenes[0], "scene0")
        life.run(1000)
        for cue, rest in pairs[:3]:
            life.touch(cue, "cue")
            life.run(GAP - 2)
            life.touch(rest, "X0")
            life.run(1000)
    given = (scenes[0], [p[0] for p in pairs[:3]], (1000,), savings.TRIES, 1, 3)
    before, _ = life.ask(*given)
    without, _ = life.ask_without(list(life.at), *given)
    after, _ = life.ask(*given)
    assert np.array_equal(before, after)
    assert without.sum() < before.sum()
