"""What is taught when memory 2 starts from a place that is only like the end of memory 1."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import alike

AT = {"A": 4, "M": 21, "B": 32, "C": 12, "N": 26, "D": 38}


@pytest.mark.parametrize("by", alike.SHIFTS)
def test_the_cue_shares_the_receptors_left_by_the_shift(by):
    at = alike.shifted(AT, by)
    assert {k: at[k] for k in AT} == AT
    for p in "MN":
        mine, cue = (set(range(at[x], at[x] + 4)) for x in (p, p.lower()))
        assert len(mine & cue) == 4 - by


def test_the_side_with_more_room_is_taken_at_every_shift():
    near = {"A": 0, "M": 10, "B": 15, "C": 44, "N": 30, "D": 36}
    assert [alike.shifted(near, by)["m"] for by in alike.SHIFTS] == [10, 9, 8, 7, 6]
    assert [alike.shifted(near, by)["n"] for by in alike.SHIFTS] == [30, 29, 28, 27, 26]
    assert alike.room(near) == 6


def test_only_memory_2_starts_from_the_cue():
    got = alike.lessons("X", 3)
    assert {x: got.count(x) for x in set(got)} == dict.fromkeys(("AM", "CN", "mB", "nD"), 20)
