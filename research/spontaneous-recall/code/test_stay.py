"""Checks of stay.py that need no long run.

python -m pytest research/spontaneous-recall/code/test_stay.py
"""

import late
import numpy as np
import stay
from late import two

AT = {"A": 2, "M": 19, "B": 39, "C": 33, "N": 25, "D": 8}
PLACES = {p: range(s, s + two.SIZE) for p, s in AT.items()}


def test_only_the_count_differs():
    got = {m: stay.teach(5200, "X", m, 320, PLACES, 3000) for m in stay.MODES}
    for mode in ("early", "late"):  # the rule so far: the fields of experiment 5
        old, new = late.teach(5200, "X", mode, 320, PLACES, 3000)[:2]
        assert got[mode][0] == old and np.array_equal(got[mode][1], new)
    left = {m: x[2] for m, x in got.items()}
    assert left["late"] < left["some"] < left["used"]  # the more is counted, the less fades
    assert abs(left["yields"] - left["used"]) < 0.01
    assert got["yields"][0] != got["used"][0]


def test_use_during_input_is_still_held():
    """With input all the time nothing is kept apart, so both ways of giving way are the same."""
    ends = []
    for apart in (False, True):
        stay.install()
        ref = stay.order.Field(stay.PHYSICS, 0, 1, 320)
        mech = stay.order.UsePlasticity(stay.dataclasses.replace(stay.grown.WIDE, idle_use=1.0))
        live = stay.order.FastLive(stay.PHYSICS, 1, mech, 4000, 320)
        g = two.GROWTH["grow"]
        stay.grow.use(live, ref.src, ref.dst, ref.w, g, 1, stay.PHYSICS.width)
        if apart:
            live.lib.sim_apart(live.ptr)
        for pokes in stay.two_recall.cycles("X", 1, PLACES)[:4]:
            for _ in range(10):  # no time without input in between
                live.inject(pokes)
                live.run(50)
        busy = live._get()[0].copy()
        live.run(1500)
        ends.append((busy, live._get()[0].copy()))
    assert np.array_equal(ends[0][0], ends[1][0])
    assert not np.array_equal(ends[0][1], ends[1][1])


def test_the_answer_of_the_plan():
    def answer(spread=0.0, **up):
        rows = []
        for i in range(24):
            up_ = {"early": 0.4, "late": 0.0, "some": 0.05, "used": 0.0, "yields": 0.35} | up
            row = {"topology": i, "usable": True, "runaway": 0}
            row |= {f"up_{m}": v + spread * (-1) ** i * (m == "used") for m, v in up_.items()}
            rows.append(row)
        return stay.over_wirings(rows)["answer"]

    assert answer() == "stiff"
    assert answer(yields=0.2, spread=0.8) == "open"
    assert answer(spread=0.4) == "yielding_does_it"
    assert answer(yields=0.0) == "lost"
    assert answer(used=0.2) == "stays_better_yielding"
    assert answer(used=0.35) == "stays"
    assert answer(early=0.0) == "no_loss"
