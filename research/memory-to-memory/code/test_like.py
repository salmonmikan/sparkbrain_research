"""Experiment 2: the places chosen, what is taught, and the lines."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import alike  # first: it puts the shared code on the path

# isort: split
import calls
import like
import two


def test_the_places_chosen_differ_and_leave_room():
    share = np.zeros((46, 15))
    for s in range(45):
        share[s + 1, s // 3] = 1.0
    at = like.choose(share, 7)
    assert set(at) == set(two.NAMES) and alike.room(at) >= alike.ROOM
    assert len({x // 3 for x in at.values()}) == 6
    assert all(abs(at[a] - at[b]) <= two.FAR for a, b in two.STEPS)
    assert at == like.choose(share, 7)
    assert like.choose(np.zeros((46, 15)), 7) == {}


def test_turned_round_differs_only_in_the_direction_of_memory_2():
    a, b = like.lessons("near", "X", 3), like.lessons("near_back", "X", 3)
    assert {x: a.count(x) for x in set(a)} == dict.fromkeys(("AM", "CN", "mB", "nD"), 20)
    for x, y in zip(a, b, strict=True):
        assert x == y if x[0] in "AC" else x == y[::-1]


def row(**lead):
    out = {f"{k}_{a}_{r}": [0.1, 0, 0] for k in calls.WHAT for a in like.ARMS for r in like.READS}
    for a in like.ARMS:
        x = lead.get(a, 0.0)
        reads = {"start": x, "elsewhere": x}
        out |= {f"lead_{a}_{r}": [reads.get(r, 0.0), 0, 0] for r in like.READS}
        out |= {f"new_{a}": 1.0}
    return out


def test_lines():
    noise = np.random.default_rng(0).normal(0, 0.01, 48)
    yes = like.over_wirings([row(near=0.2 + x, half=0.1 - x) for x in noise])["verdict"]
    assert all(yes.values()) and tuple(yes) == like.JUDGED
    few = like.over_wirings([row(near=0.5 if i < 30 else -0.01) for i in range(48)])
    assert few["lead_near_start"][1] > 0 and not few["verdict"]["near_call"]
    flat = like.over_wirings([row(near=0.2 + x, near_back=0.2, apart=0.2) for x in noise])
    assert not flat["verdict"]["by_direction"] and not flat["verdict"]["by_likeness"]
    assert not flat["verdict"]["half_call"] and flat["verdict"]["near_call"]
