"""Hand-run checks: python -m pytest research/surprise-birth/code/test_exp6.py"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path[:0] = [str(Path(__file__).resolve().parent)]

import exp6  # noqa: E402
from exp6 import Case  # noqa: E402

SHORT = {
    "busy": Case(5, 1, (0, 0.5), 0.5),
    "quiet": Case(5, 6, (0, 0.5), 0.5, first=False, quiet=True),
}


@pytest.fixture(autouse=True)
def short(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(exp6, "CASES", SHORT)


def test_a_pair_with_a_spark_is_kept_and_one_without_starts_over() -> None:
    rows = exp6.returned((77, ("reuse",), ("busy", "quiet"), 41))
    busy, quiet = rows
    assert busy["there"] == [True] * 3 + [False] * 3  # the fresh ones were never there
    assert busy["born"][:3] == [0, 0, 0]
    assert quiet["there"] == [False] * 6  # 5 comings last about 4 minutes
    assert max(quiet["born"]) == 1


def test_asking_at_the_start_leaves_the_life_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    args = (77, ("reuse", "own"), ("busy",), 41)
    often = exp6.returned(args)
    monkeypatch.setattr(exp6, "CASES", {"busy": Case(5, 1, (0.5,), 0.5)})
    for a, b in zip(often, exp6.returned(args), strict=True):
        assert a["before"] == b["before"]
        assert {g: x[-1] for g, x in a["then"].items()} == {g: x[-1] for g, x in b["then"].items()}
        assert [a[k] for k in ("born", "max_hz")] == [b[k] for k in ("born", "max_hz")]


def test_with_free_it_does_not_matter_when_it_is_asked(monkeypatch: pytest.MonkeyPatch) -> None:
    args = (77, ("reuse", "own"), ("busy",), 41)
    few = exp6.returned(args, free=True)
    monkeypatch.setattr(exp6, "CASES", {"busy": Case(5, 1, (0, 0.1, 0.2, 0.35, 0.5), 0.5)})
    for a, b in zip(few, exp6.returned(args, free=True), strict=True):
        assert a["before"] == b["before"]
        assert {g: x[-1] for g, x in a["then"].items()} == {g: x[-1] for g, x in b["then"].items()}
        assert [a[k] for k in ("born", "max_hz")] == [b[k] for k in ("born", "max_hz")]


def test_area() -> None:
    asked = np.array([0.0, 1, 2, 4])
    assert exp6.area(np.array([[1.0, 1, 0, 0]]), asked, 2).tolist() == [0.75]
    assert exp6.area(np.array([[1.0, 1, 1, 1]]), asked, 4).tolist() == [1]
