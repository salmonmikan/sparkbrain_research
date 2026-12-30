"""Hand-run checks: python -m pytest research/rule-reversal/code/test_exp8.py"""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import exp7  # noqa: E402
from exp3 import Plan, live  # noqa: E402
from exp8 import ARMS, PLANS  # noqa: E402
from scene import stimuli  # noqa: E402
from voice import Voice  # noqa: E402

SEED = 7


class Heard(Voice):
    """Writes down every touch."""

    log: list[tuple[tuple[int, ...], str]] = []

    def touch(self, places: tuple[int, ...], label: str) -> dict[str, Any]:
        self.log.append((tuple(places), label))
        return super().touch(places, label)


def touched(plan: Plan, seed: int = SEED) -> list[tuple[tuple[int, ...], str]]:
    Heard.log = []
    live(seed, "plain", plan, seed, ARMS, Heard)
    return [x for x in Heard.log if not x[1].startswith("scene")]


def test_the_parts_are_those_of_experiment_7() -> None:
    for name, plan in PLANS.items():
        part, odd = name.rstrip("0123456789"), int(name.lstrip("alikechngd"))
        assert plan == replace(exp7.PLANS[part], arms=plan.arms, odd=odd / 100)


@pytest.mark.parametrize("scenes", [2, 4])
def test_only_the_rest_of_an_exception_differs(scenes: int) -> None:
    plan = Plan(12, 0, 2, (), ("plain",), more=(1000,), scenes=scenes, drawn=4, alike=scenes == 4)
    even, odd = touched(plan), touched(replace(plan, odd=0.4))
    pairs, _ = stimuli(SEED, 4, scenes == 4)
    pairs = pairs[: 3 * scenes]
    assert [p for p, _ in even[::2]] == [p for p, _ in odd[::2]]  # the cues
    other = [(a, b, c) for a, b, c in zip(even[::2], even[1::2], odd[1::2], strict=True)
             if b != c]  # fmt: skip
    assert 0.2 < len(other) / (len(even) / 2) < 0.6
    for (cue, _), (rest, _), (instead, label) in other:
        assert instead != rest and (cue, instead) in pairs
        assert pairs["XYZW".index(label[0]) * 3 + int(label[1])] == (cue, instead)


def test_after_the_swap_an_exception_is_the_old_rule() -> None:
    plan = Plan(8, 0, 2, (), ("plain",), more=(1000,), swap=4)
    even, odd = touched(plan), touched(replace(plan, odd=1.0))
    for (_, a), (_, b) in zip(even, odd, strict=True):
        assert {a[0], b[0]} == {"X", "Y"} and a[1:] == b[1:]
