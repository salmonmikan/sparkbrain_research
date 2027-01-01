"""The first order comes back after longer and longer gaps, both arms are taught the same, and the
lines read as in the plan."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import returns
import wider

AT = [0, 9, 20, 30, 40, 50]


def test_what_is_taught():
    got, never = wider.drawn(5, 14001, AT), returns.drawn(5, 14001, AT, 27)[False]
    assert [i for i, o in enumerate(got) if o == got[0]] == [0, 3, 8, 17, 26]
    assert all(got[i] == never[i] for i in range(27) if i not in (0, *wider.RETURNS))
    assert wider.NEW == list(range(18, 26))
    assert all(len(set(got[i]) & set(got[0])) == 1 for i in wider.NEW)
    plain, again = wider.ARMS.values()
    assert again[0] == plain[0] and again[1][:-1] == plain[1] and again[1][-1] == 0.25


def made(gain, left, fresh=0.4, wirings=6):
    """Lives in which late new orders gain ``gain`` (per arm) and the first order is worth 0.4
    when taught, then ``left`` (per arm)."""
    orders = np.array([wider.drawn(5, 14001 + w, AT) for w in range(wirings)])
    looks, newborn = np.zeros((wirings, 2, 27, 2, 6, 6)), np.zeros((wirings, 8, 2, 6, 6))

    def add(m, o, x):
        for a, b in ((0, 1), (1, 2), (0, 2)):
            m[o[a], o[b]] += x

    for w in range(wirings):
        wobble = 0.001 * w
        for i in range(2):
            add(looks[w, i, 0, 1], orders[w, 0], 0.4 + wobble)
            for r in wider.LONG:
                add(looks[w, i, r, 0], orders[w, 0], left[i] + wobble)
            for r in wider.NEW:
                looks[w, i, r, 1] = looks[w, i, r, 0]
                add(looks[w, i, r, 1], orders[w, r], gain[i] + wobble)
        for k, r in enumerate(wider.NEW):
            add(newborn[w, k, 1], orders[w, r], fresh + wobble)
    return dict(
        looks=looks, newborn=newborn, orders=orders, counts=np.ones((wirings, 2, 27, 4)),
        wiring=np.arange(wirings), tried=np.array(wirings),
    )  # fmt: skip


def test_the_lines():
    out = wider.summarise(made((0.3, 0.3), (0.0, 0.3)))
    assert abs(out["learns_again"][0] - 0.1) < 0.01 and abs(out["left_again"][0] - 0.3) < 0.01
    assert abs(out["rule_matters"][0] - 0.3) < 0.01 and abs(out["rule_costs"][0]) < 0.01
    assert set(out["verdict"].values()) == {"met", "all"}
    # whether half is left, and whether new orders go in, are read beside the answer
    got = wider.summarise(made((0.3, 0.1), (0.0, 0.1)))["verdict"]
    assert got["remembers"] == got["learns"] == "missed" and got["answer"] == "all"
    got = wider.summarise(made((0.3, 0.3), (0.3, 0.2)))["verdict"]
    assert got["plain_loses"] == got["rule_matters"] == "missed" and got["answer"] == "not all"
    assert wider.judge({k: [0.1, -0.1, 0.3] for k in (
        "remembers_plain", "rule_matters", "learns_again", "remembers_again"
    )})["answer"] == "open"  # fmt: skip
