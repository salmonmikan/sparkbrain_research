"""Hand-run checks: python -m pytest research/context-in-field/code/test_fades.py"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import fades  # noqa: E402
import handed  # noqa: E402
from exp2 import replace  # noqa: E402
from uneven import LateLone  # noqa: E402

SEED = 9
SHORT = replace(fades.PLANS["alike"], visits=40, learn=16, tests=(16, 40))


@pytest.fixture(autouse=True)
def short(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(fades.PLANS, "alike", SHORT)
    monkeypatch.setitem(handed.PLANS, "alike", SHORT)


def test_reading_twice_leaves_the_life_as_it_was() -> None:
    once = handed.job((SEED, ("ring_told",), "alike"))[0]
    twice = fades.job((SEED, ("ring_told",), "alike"))[0]
    again = twice.pop("again")
    once.pop("heard_by")
    assert twice == once
    assert len(again) == sum(len(t["hits"]) for t in twice["tests"])


def test_the_second_reading_has_nothing_faded(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[float] = []

    class Spy(LateLone):
        def ask(self, *given: Any) -> Any:
            now = self.g.state()
            seen.append(min(now["w"][now["src"] == u].mean() for u in self.at) / self.birth.push)
            return super().ask(*given)

    monkeypatch.setattr(fades, "Lone", type("Lone", (fades.Twice, Spy), {}))
    fades.job((SEED, ("ring_told",), "alike"))
    first, second = seen[::2], seen[1::2]
    assert min(first) < 0.99
    assert min(second) > 0.999999
