"""Hand-run checks: python -m pytest research/similar-stimuli/code/test_exp9.py"""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

sys.path[:0] = [str(Path(__file__).resolve().parent)]

import exp9  # noqa: E402

# isort: split
import numpy as np  # noqa: E402
import pytest  # noqa: E402
from exp5 import FIRST, world  # noqa: E402
from narrow import Entry  # noqa: E402
from near import on_or_next  # noqa: E402


def short(monkeypatch: Any) -> None:
    monkeypatch.setattr(exp9, "SLOTS", 160)
    monkeypatch.setattr(exp9, "TURN", 96)
    monkeypatch.setattr(exp9, "AT", (0, 16))
    monkeypatch.setattr(exp9, "TRIES", 1)


def test_what_follows_after_the_turn_is_new() -> None:
    for seed in range(300):
        cues, rests, _ = world(np.random.default_rng([seed, 51]))
        cues, rests = cues[:FIRST], rests[:FIRST]
        new = exp9.other_rests(cues, rests, np.random.default_rng([seed, 90]))
        assert len(new) == len(exp9.CHANGED)
        assert all(on_or_next(r, cues[i]) == 0 for i, r in zip(exp9.CHANGED, new, strict=True))
        every = [*rests, *new]
        assert all(len(set(a) & set(b)) <= 1 for a in new for b in every if a is not b)


def test_same_clock_and_same_life_until_the_turn(monkeypatch: Any) -> None:
    short(monkeypatch)
    turn = {a: exp9.job((7, a, 900, "turn")) for a in ("proven", "second", "own")}
    fresh = exp9.job((7, "proven", 900, "fresh"))
    assert {r["births"][-1][0] < 210_000 for r in turn.values()} == {True}
    assert len({len(r["alive"]) for r in [*turn.values(), fresh]}) == 1
    assert all(r["rests"] == fresh["rests"] and len(r["rests"]) == FIRST + 2 for r in turn.values())
    assert not any(b[1][0] in "01" for b in fresh["births"] if b[1][-1] != "n")
    assert any(b[1] in ("0n", "1n") for b in fresh["births"])
    assert turn["proven"]["whole"] == turn["second"]["whole"] == 0 < turn["own"]["whole"]


def test_a_record_with_a_top_is_a_walk_between_two_walls() -> None:
    life = exp9.build(1, "cap10", 1000, 900)
    side = np.array([False, False, True])
    e = Entry(np.arange(3), np.ones(3), np.ones(3), np.ones(3), side)
    rng, lead = np.random.default_rng(0), 0.0
    for _ in range(300):
        right = bool(rng.random() < 0.6)
        e.right, e.wrong = e.right + right, e.wrong + (not right)
        lead = min(10.0, max(0.0, lead + (1 if right else -1)))
        assert life.lead(e) == lead == life.lead(e)  # asked twice, counted once
        assert life.share(e) == pytest.approx(1 / (1 + lead / 10))
    e.right += 1  # and with no top, the whole record counts
    life.prove = replace(life.prove, most=0.0)
    assert life.share(e) == pytest.approx(1 / (1 + max(0, e.right - e.wrong) / 10))


def test_own_takes_the_loss_in_full_only_when_its_whole_cue_came() -> None:
    life = exp9.build(1, "own", 1000, 900)
    side = np.array([False, False, False, True])

    def loses(used: list[bool]) -> float:
        e = Entry(np.arange(4), np.ones(4), np.ones(4), np.ones(4), side)
        e.right = 30
        life.taken.clear()
        life.lose(e, np.array(used))
        return life.taken[0]

    assert loses([True, True, True, False]) == 1.0
    assert loses([True, True, False, False]) == pytest.approx(0.25)
    assert life.whole == 1
