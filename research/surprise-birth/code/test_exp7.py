"""Hand-run checks: python -m pytest research/surprise-birth/code/test_exp7.py"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path[:0] = [str(Path(__file__).resolve().parent)]

import exp7  # noqa: E402


def test_the_last_coming_is_at_the_same_time_in_every_plan() -> None:
    for seed in (77, 78):
        lasts = set()
        for plan in exp7.PLANS:
            at, taken, last = exp7.layout(seed, plan)
            each = 1 if plan == "once" else exp7.TIMES
            assert sorted(taken.values()) == sorted([0, 1, 2] * each)
            end = max(taken) - 2
            if plan == "early":
                assert at[last] - at[end] == pytest.approx(exp7.SPAN * exp7.MINUTE, abs=1600)
            else:
                assert end == last
            lasts.add((last, int(at[last]), tuple(at[:5])))
        assert len(lasts) == 1


def test_the_gaps() -> None:
    assert np.diff(exp7.PLANS["grow"]).tolist() == [-0.5 * k for k in range(1, 10)]
    assert exp7.PLANS["grow"][0] == exp7.PLANS["even"][0] == exp7.SPAN
    assert exp7.PLANS["grow"][-1] == exp7.PLANS["even"][-1] == exp7.PLANS["short"][-1] == 0
    assert {len(p) for n, p in exp7.PLANS.items() if p and n != "once"} == {exp7.TIMES}


def test_asking_changes_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(exp7, "SPAN", 1.0)
    monkeypatch.setitem(exp7.PLANS, "even", (1.0, 0.5, 0.0))
    monkeypatch.setattr(exp7, "TIMES", 3)
    kept = ("before", "used", "born", "max_hz")
    got = []
    for ask, way in (((0, 0.2, 0.4), (0.25, 0.75)), ((0.4,), ())):
        monkeypatch.setattr(exp7, "ASK", ask)
        monkeypatch.setattr(exp7, "ON_THE_WAY", way)
        got.append(exp7.lived((77, ("reuse", "own"), ("row", "even"), 41)))
    for a, b in zip(*got, strict=True):
        assert [a[k] for k in kept] == [b[k] for k in kept]
        assert a["after"][-1] == b["after"][-1]
        assert len(a["way"]) == (2 if a["plan"] == "even" else 0)
