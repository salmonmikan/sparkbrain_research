"""The teaching cycles and the readout of order.py, where the answer is known."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import order


def _at(rows, units):
    return {t for t, r, _ in rows if r in units}


def test_arms_give_every_place_the_same_number_of_pokes():
    for arm in ("LR", "RL", "mixed", "apart"):
        for swap in (False, True):
            rows = order.cycle(arm, swap)
            assert sorted(r for _, r, _ in rows) == [0, 1, 2, 3, 12, 13, 14, 15]
    assert _at(order.cycle("LR", False), range(4)) == {0.0}
    assert _at(order.cycle("RL", False), range(4)) == {float(order.GAP_MS)}
    assert _at(order.cycle("mixed", True), range(12, 16)) == {0.0}
    a, b = order.cycle("MR", False), order.cycle("ML", False)
    assert sorted(r for _, r, _ in a) == sorted(r for _, r, _ in b)


def test_connected_needs_every_step():
    on = np.zeros((4, 4, order.RUN_MS), bool)
    on[0, 0, 10] = on[0, 2, 50] = on[0, 1, 90] = True  # 0 -> 2 -> 1
    on[1, 0, 10] = on[1, 1, 90] = True  # a gap of 80 ms
    on[2, 2, 50] = on[2, 1, 90] = True  # never started from 0
    on[3, 0, 60] = on[3, 1, 90] = True  # 0 came on too late to be the poke's
    assert order.connected(on, 0, 1).tolist() == [True, False, False, False]


def test_swapping_keeps_times_and_names():
    rng = np.random.default_rng(0)
    on = rng.random((30, 5, order.RUN_MS)) < 0.01
    new = order.swapped(on, np.random.default_rng(1))
    assert (new.sum(1) <= 1).sum() and not (new == on).all()
    lost = on.sum() - new.sum()  # two of one name landing on the same ms count once
    assert 0 <= lost <= 0.02 * on.sum()


def test_place_assembly_is_the_one_only_that_place_turns_on():
    x = np.zeros((2, 4, 10, 5, order.RUN_MS), bool)
    x[:, 1:, :, 3, 10] = True  # every poke turns 3 on
    x[:, 1, :8, 0, 10] = x[:, 2, :7, 1, 10] = x[:, 3, :9, 2, 10] = True
    assert order.place_assemblies(x) == {"L": (0, 0.8), "M": (1, 0.7), "R": (2, 0.9)}


def test_teaching_changes_only_with_the_arm_and_repeats():
    a, b = (order.teach(1, arm, 41) for arm in ("LR", "LR"))
    c = order.teach(1, "RL", 41)
    assert a == b and a.keys() == c.keys() and a != c
