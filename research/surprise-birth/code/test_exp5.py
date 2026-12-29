"""Hand-run checks: python -m pytest research/surprise-birth/code/test_exp5.py"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path[:0] = [str(Path(__file__).resolve().parent)]

import exp5  # noqa: E402


def test_the_stopped_pairs_come_as_often_as_said_and_never_again() -> None:
    for seed in range(20):
        pairs, order, stay, new = exp5.stimuli(seed, 30)
        assert np.bincount(order).tolist() == [5, 5, 5, 20, 20, 20]
        assert sorted(order[-6:]) == list(range(6))  # all of them end together
        assert not set(pairs) & {*stay, *new}
        assert len(new) == 60


def test_asking_leaves_the_life_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    args = (77, ("reuse", "own"), ("busy",), 41, 6)
    often = exp5.stopped(args)
    monkeypatch.setattr(exp5, "ASK", (0, 6))
    for a, b in zip(often, exp5.stopped(args), strict=True):
        assert a["told"]["few"][-1] == b["told"]["few"][-1]
        assert [a[k] for k in ("gone", "alive", "max_hz")] == [
            b[k] for k in ("gone", "alive", "max_hz")
        ]


def test_crossing() -> None:
    asked = np.array([0.0, 1, 2, 4])
    assert exp5.crossing(np.array([1.0, 1.0, 0.5, 0.5]), asked) == 1.5
    assert exp5.crossing(np.array([1.0, 0.7, 0.9, 0.9]), asked) == 4  # one low asking is noise
    assert exp5.crossing(np.array([0.5, 0.5, 0.9, 0.9]), asked) == 0
    assert exp5.crossing(np.array([1.0, 1.0, 1.0, 0.5]), asked) == 3


def test_held_needs_all_of_its_minutes() -> None:
    kept = {f"{f}_{g}": np.ones((3, 9)) for f in ("reuse", "own") for g in exp5.GROUPS}
    short = exp5.held(kept, np.array(exp5.ASK[:9], float))  # asked up to 6 min
    assert set(short) == {"reuse_few", "own_few", "reuse-own_few"}
    assert short["reuse_few"][0] == 1
    whole = {k: np.ones((3, len(exp5.ASK))) for k in kept}
    assert exp5.held(whole, np.array(exp5.ASK, float))["reuse_many"][0] == 1
