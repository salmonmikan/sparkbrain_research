"""The made-up fields of aside.py put back what they say, and the lines read as in the plan."""

import aside
import numpy as np
import pytest


def made(before, after, back, unfaded, new=(0.3, 0.1)):
    """Looks in which every lead is what is asked for, in four wirings that differ a little.
    What was pushed aside and the links on the route win nothing back."""
    n, orders = 4, np.array([[(0, 1, 2), (3, 4, 5)]] * 4)
    looks, other = np.zeros((n, 2, 2, 2, 6, 6)), np.zeros((n, 6, 6, 6))

    def put(m, order, lead):
        m[order[0], order[1]] += lead
        m[order[1], order[2]] += lead
        m[order[0], order[2]] += lead

    for w in range(n):
        by = 0.001 * w
        for a in range(2):
            put(looks[w, a, 0, 1], (0, 1, 2), 0.2 + by)
            put(looks[w, a, 1, 0], (0, 1, 2), before[a] + by)
            put(looks[w, a, 1, 1], (0, 1, 2), after[a] + 2 * by)
            put(looks[w, a, 1, 1], (3, 4, 5), new[a] + by * (1 - a))
        for i, lead in enumerate((back, after[0], unfaded, after[0], back, after[0])):
            put(other[w, i], (0, 1, 2), lead + by * (2 if i == 5 else 1 - i / 5))
    return {"looks": looks, "made": other, "orders": orders, "tried": np.array(n)}


def test_the_lines():
    out = aside.summarise(made((0.3, 0.2), (0.1, 0.19), 0.28, 0.25))
    assert out["again_differs"] == 0
    for k, x in {"loses": 0.2, "won_back": 0.18, "faded": 0.15, "pushed": 0, "by_route": 0,
                 "others_not_route": 0.18, "room_keeps": 0.19, "room_costs": 0.2,
                 "more_left_with_room": 0.09}.items():  # fmt: skip
        assert out[k][0] == pytest.approx(x, abs=0.01), k
    assert set(out["verdict"].values()) == {"met", "yes"}
    got = aside.summarise(made((0.3, 0.4), (0.1, 0.1), 0.05, 0.02, (0.1, 0.3)))["verdict"]
    missed = {k for k, v in got.items() if v == "missed"}
    assert missed == {"faded", "others_not_route", "room_keeps", "room_costs"}
    assert got["why"] == got["price"] == "no" and got["loses"] == "met"
    flat = dict.fromkeys((*aside.WHY, *aside.PRICE), [0.1, -0.1, 0.3])
    assert aside.judge(flat)["why"] == aside.judge(flat)["price"] == "open"
