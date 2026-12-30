"""Checks of late.py that need no long run.

python -m pytest research/spontaneous-recall/code/test_late.py
"""

import late
import mend
import numpy as np
from late import two

AT = {"A": 2, "M": 19, "B": 39, "C": 33, "N": 25, "D": 8}
PLACES = {p: range(s, s + two.SIZE) for p, s in AT.items()}
WAIT = 500


def test_what_the_wait_does_to_the_field():
    got = {m: late.teach(5200, "X", m, 320, PLACES, WAIT)[:2] for m in late.MODES}
    old, new = mend.teach(5200, "X", "rest", 320, PLACES, 0)[0][:2]
    assert got["early"][0] == old and np.array_equal(got["early"][1], new)  # as in experiment 2
    assert got["after"][0] == got["late"][0]  # taught alike, only read differently
    for mode in ("early", "frozen", "before"):
        assert got[mode][0] != got["late"][0]


def test_the_first_weights_come_back():
    late.install()
    ref = late.order.Field(late.PHYSICS, 0, 1, 320)
    mech = late.order.UsePlasticity(late.grown.WIDE)
    live = late.order.FastLive(late.PHYSICS, 1, mech, 3000, 320)
    grow = two.GROWTH["grow"]
    late.grow.use(live, ref.src, ref.dst, ref.w, grow, 1, late.PHYSICS.width)
    k = int((ref.w > 0).sum())
    first = live._get()[0][:k].copy()
    live.run(2000)
    faded = live._get()[0][:k] / first
    assert 0.9 < faded.mean() < 0.97  # to about 0.4 after 20 s
    live.lib.sim_back(live.ptr)
    assert np.array_equal(live._get()[0][:k], first)
    assert not live._get()[0][k:].any()  # no connection came of it


def test_old_connections_are_scaled_to_the_other_field():
    old = {(0, 2): 1.0, (1, 2): 3.0, (0, 1): 2.0}
    new = np.array([[1, 2, 2.0, 1.0]])
    like = ({(0, 2): 4.0, (1, 2): 4.0, (0, 1): 1.0}, np.array([[1, 2, 6.0, 1.0]]))
    got = late.strengthen(old, new, like, 3)  # into 2: 14 there, 2 are new here, so 12
    assert got == {(0, 2): 3.0, (1, 2): 9.0, (0, 1): 1.0}


def test_the_answer_of_the_plan():
    def answer(spread=0.0, **up):
        rows = []
        for i in range(24):
            row = {"topology": i, "usable": True, "runaway": 0}
            up_ = {"late": 0.05, "early": 0.4, "frozen": 0.35, "before": 0.35, "after": 0.05} | up
            row |= {f"up_{m}": v + spread * (-1) ** i * (m == "after") for m, v in up_.items()}
            rows.append(row)
        return late.over_wirings(rows)["answer"]

    assert answer() == "faded"
    assert answer(after=0.3) == "unread"
    assert answer(spread=0.4) == "faded_or_unread"
    assert answer(before=0.05) == "harder"
    assert answer(frozen=0.05) == "harder"
    assert answer(early=0.05) == "no"


def test_orders_are_counted_in_the_field_they_came_from():
    a = {p: i for i, p in enumerate(two.NAMES)}
    n = len(late.ARMS)
    at = late.ARMS.index(("Y", "before"))
    free = [(at, 0, a[p], 1000 * k + 20 * i) for k in range(8) for i, p in enumerate("AMD")]
    raw = {"seeds": np.arange(1), "quiet_ms": np.array(60_000), "free": np.array(free)}
    own, mixed = late.per_minute(raw)
    assert own.shape == (n, 1, 2) and own[at, 0].tolist() == [8, 0]
    assert own.sum() == 8 and mixed.sum() == 0
