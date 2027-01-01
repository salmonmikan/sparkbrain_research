"""The first order comes back every third round, new orders share one place with it, and the
lines read as in the plan."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import returns

AT = [0, 9, 20, 30, 40, 50]


def test_what_is_taught():
    got = returns.drawn(5, 14001, AT, 27)
    first, never, back = got[True][0], got[False], got[True]
    assert len(never) == len(back) == 27 and first not in never[1:]
    assert all((back[i] == first) == (i % 3 == 0) for i in range(27))
    assert all(back[i] == never[i] for i in range(27) if i % 3)
    assert all(len(set(o)) == 3 and len(set(o) & set(first)) == 1 for o in never[1:])
    assert returns.late(27, True) == [19, 20, 22, 23, 25, 26]
    assert returns.late(27, False) == [18, 21, 24]


def made(gain, left, fresh=0.4, n=27, wirings=6):
    """Lives in which late new orders gain ``gain`` (per arm) and the first order is worth 0.4
    when taught, then ``left`` (per arm)."""
    taught = [returns.drawn(5, 14001 + w, AT, n) for w in range(wirings)]
    orders = np.array([[t[back] for back in returns.ARMS.values()] for t in taught])
    new = returns.late(n, True)
    looks, newborn = np.zeros((wirings, 2, n, 2, 6, 6)), np.zeros((wirings, len(new), 2, 6, 6))

    def put(m, o, x):
        m[o[0], o[1]] = m[o[1], o[2]] = m[o[0], o[2]] = x

    for w in range(wirings):
        wobble = 0.001 * w
        for i in range(2):
            for r, o in enumerate(orders[w, i]):
                if r in new:
                    put(looks[w, i, r, 1], o, gain[i] + wobble)
                else:
                    put(looks[w, i, r, 1], o, 0.4 + wobble)
                    put(looks[w, i, r, 0], orders[w, i, 0], left[i] + wobble if r else 0)
        for k, r in enumerate(new):
            put(newborn[w, k, 1], orders[w, 0, r], fresh + wobble)
    counts = np.ones((wirings, 2, n, 4))
    wiring, tried = np.arange(wirings), np.array(wirings)
    return dict(
        looks=looks, newborn=newborn, orders=orders, counts=counts, wiring=wiring, tried=tried
    )


def test_the_lines():
    out = returns.summarise(made((0.3, 0.3), (0.0, 0.3)))
    assert abs(out["learns_back"][0] - 0.1) < 0.01 and abs(out["left_back"][0] - 0.3) < 0.01
    assert set(out["verdict"].values()) == {"met", "all"}
    # what comes back need not keep half for the answer; that is read apart
    got = returns.summarise(made((0.3, 0.3), (0.0, 0.1)))["verdict"]
    assert got["remembers"] == "missed" and got["answer"] == "all"
    got = returns.summarise(made((0.3, 0.1), (0.3, 0.2)))["verdict"]
    assert got["learns"] == got["forgets"] == got["returning_matters"] == "missed"
    assert got["answer"] == "not all"
    assert returns.judge({k: [0.1, -0.1, 0.3] for k in (
        "learns_back", "remembers_gone", "returning_matters", "remembers_back"
    )})["answer"] == "open"  # fmt: skip
