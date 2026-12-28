"""The teaching cycles and the relay readout of relay.py, where the answer is known."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import order
import relay


def test_every_arm_pokes_each_place_once_in_every_cycle():
    for arm in relay.ARMS[1:]:
        for pokes in relay.cycles(arm, 3):
            want = sorted(r for p in order.PLACES.values() for r in p)
            assert sorted(r for _, r, _ in pokes) == want


def _when(pokes):
    return {p: min(t for t, r, _ in pokes if r in units) for p, units in order.PLACES.items()}


def test_order_of_the_arms():
    assert _when(relay.cycles("LMR", 0)[0]) == {"L": 0, "M": 40, "R": 80}
    assert _when(relay.cycles("RML", 0)[0]) == {"R": 0, "M": 40, "L": 80}
    assert _when(relay.cycles("skipLR", 0)[0]) == {"L": 0, "R": 80, "M": 290}
    seen = ["".join(sorted("LMR", key=_when(c).get)) for c in relay.cycles("shuffled", 0)]
    assert sorted(seen.count(o) for o in relay.ORDERS) == [3, 3, 3, 3, 4, 4]


def test_relayed_needs_the_middle_between_the_ends():
    on = np.zeros((6, 3, relay.RUN_MS), bool)
    on[0, 0, 10] = on[0, 1, 90] = on[0, 2, 170] = True  # two steps of exactly 80 ms
    on[1, 0, 10] = on[1, 1, 91] = on[1, 2, 120] = True  # the first step is 81 ms
    on[2, 0, 10] = on[2, 2, 40] = on[2, 1, 60] = True  # the end before the middle
    on[3, 0, 10] = on[3, 1, 10] = on[3, 2, 40] = True  # the middle at the same ms
    on[4, 0, 60] = on[4, 1, 80] = on[4, 2, 100] = True  # the start is not the poke's
    on[5, 0, 10] = on[5, 1, 11] = on[5, 2, 12] = True
    assert relay.relayed(on, 0, 1, 2).tolist() == [True, False, False, False, False, True]


def test_a_life_repeats():
    owner = np.arange(128) % 12
    a, b = (relay.life((1, "shuffled", 41, owner, order.exp1.PHYSICS)) for _ in range(2))
    assert (a[0] == b[0]).all() and a[1] == b[1] and (a[2] == b[2]).all()
