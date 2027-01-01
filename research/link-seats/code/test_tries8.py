"""The kept looks of the small tries give the numbers that the plan of experiment 8 names."""

import numpy as np
import returns
import tries8


def test_kept_looks_give_the_numbers_of_the_plan():
    lines = tries8.tables(np.load(tries8.KEPT)).splitlines()
    rows = [line.split() for line in lines]
    assert ["slow4", "27.9", "14.0", "23.6", "14.5"] in rows
    assert ["plain", "16.7", "0.5", "17.6", "12.0"] in rows
    assert ["slow4_4h", "4", "11.5", "14.6", "2.8%"] in rows


def test_slower_means_a_smaller_step_of_the_clock():
    step = {arm: how[1][0] for arm, (_, how) in tries8.ARMS.items()}
    assert step["slow16"] < step["slow4"] < step["plain"] < step["fast4"] < step["fast16"]
    assert step["plain"] == returns.FIELD[0]


def test_first_order_comes_back_when_the_note_says():
    at = np.load(tries8.KEPT)["slow4_orders"][0]
    same = [i for i, order in enumerate(at) if np.array_equal(order, at[0])]
    assert same == list(tries8.WIDER)
