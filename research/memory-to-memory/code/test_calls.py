"""What is taught in each arm, and how the result is counted."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import linking  # first: it puts the shared code on the path

# isort: split
import calls
import two


@pytest.mark.parametrize("arm", calls.ARMS)
@pytest.mark.parametrize("pair", two.PAIRS)
def test_start_and_end_are_shown_together_only_in_whole(arm, pair):
    got = linking.lessons(arm, pair, 3)
    together = [x for x in got if {"A", "B"} <= set(x) or {"A", "D"} <= set(x)]
    assert bool(together) == (arm == "whole")


@pytest.mark.parametrize("arm, back", [("turns", "turns_back"), ("pieces", "backward")])
def test_the_comparison_differs_only_in_the_direction_of_memory_2(arm, back):
    a, b = linking.lessons(arm, "X", 3), linking.lessons(back, "X", 3)
    assert len(a) == len(b) == 4 * two.CYCLES
    for x, y in zip(a, b, strict=True):
        assert x == y if x[0] in "AC" else x == y[::-1]


def test_each_way_is_taught_as_often_and_blocks_take_turns():
    got = linking.lessons("turns", "Y", 5)
    assert {x: got.count(x) for x in set(got)} == dict.fromkeys(("AM", "CN", "MD", "NB"), 20)
    first = np.array([x[0] in "AC" for x in got]).reshape(8, -1)
    assert (first == first[:, :1]).all() and first[:, 0].tolist() == [True, False] * 4
    assert all(x[0] in "AC" for x in linking.lessons("pieces", "Y", 5)[: 2 * two.CYCLES])


def row(lead, back):
    names = [f"{k}_{a}_{r}" for k in calls.WHAT for a in calls.ARMS for r in calls.READS]
    out = {k: [0.1, 0, 0] for k in names}
    for a in calls.ARMS:
        out |= {f"lead_{a}_{r}": [0.0, 0, 0] for r in calls.READS}
        out |= {f"middle_first_{a}": 0.5, f"new_{a}": 1.0}
    out["lead_turns_start"] = out["lead_turns_elsewhere"] = [lead, 0, 0]
    out["lead_turns_back_start"] = [back, 0, 0]
    return out


def test_lines():
    noise = np.random.default_rng(0).normal(0, 0.01, 32)
    yes = calls.over_wirings([row(0.2 + x, 0.0) for x in noise])["verdict"]
    assert yes == {
        "turns_call": True,
        "by_direction": True,
        "through_middle": True,
        "pieces_call": False,
        "turns_help": True,
    }
    few = calls.over_wirings([row(0.5 if i < 20 else -0.01, 0.0) for i in range(32)])
    assert few["lead_turns_start"][1] > 0 and not few["verdict"]["turns_call"]
    same = calls.over_wirings([row(0.2 + x, 0.2 - x) for x in noise])["verdict"]
    assert not same["by_direction"]
