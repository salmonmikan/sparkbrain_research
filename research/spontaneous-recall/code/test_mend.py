"""Checks of mend.py that need no long run.

python -m pytest research/spontaneous-recall/code/test_mend.py
"""

import mend
import numpy as np
from mend import two

AT = {"A": 2, "M": 19, "B": 39, "C": 33, "N": 25, "D": 8}
PLACES = {p: range(s, s + two.SIZE) for p, s in AT.items()}


def poke(place):
    return [[r, c] for _, r, c in mend.order.poke(place)]


def test_the_added_slots_poke_the_named_part_of_each_order():
    for arm, extra, seed in (("X", "second", 5), ("Y", "first", 6), ("new", "whole", 7)):
        base, more = mend.slots(arm, extra, seed, PLACES, 4)
        assert len(base) == 2 * two.CYCLES and len(more) == 8
        assert bool(base[0]) == (arm != "new")
        orders = two.orders("separate", mend.pair_of(arm, seed))
        want = [[PLACES[o[i]] for i in mend.PART[extra]] for o in orders]
        seen = []
        for pokes in more:
            times = sorted({t for t, _, _ in pokes})
            assert times == [mend.relay.GAP_MS * i for i in range(len(times))]
            got = [
                next(p for p in PLACES.values() if [x for t, *x in pokes if t == u] == poke(p))
                for u in times
            ]
            seen.append(want.index(got))
        assert sorted(seen) == [0] * 4 + [1] * 4
    assert mend.slots("X", "rest", 5, PLACES, 4)[1] == [[]] * 8


def test_what_is_added_changes_nothing_before_it():
    rest, second = (mend.teach(5200, "X", e, 320, PLACES, 1) for e in ("rest", "second"))
    assert rest[0][0] == second[0][0] and np.array_equal(rest[0][1], second[0][1])
    assert rest[1][0] != second[1][0]


def test_the_answer_of_the_plan():
    def answer(rest, second, first, spread=0.0, silent_none=False):
        rows = []
        for i in range(24):
            row = {"topology": i, "usable": True, "runaway": 0, "highest": 12.0}
            for group in ("silent", "silent_left", "silent_gone", "up", "all", "both", "clean"):
                values = {"rest": rest, "second": second, "first": first, "whole": second}
                for extra, v in values.items():
                    row[f"{group}_{extra}"] = v + spread * (-1) ** i * (extra == "second")
            rows.append(row | {"new_second": 0.0, "new_whole": 0.0})
        if silent_none:  # a wiring in which every order came up says nothing
            rows[0] |= {f"silent_{e}": None for e in mend.PART}
        return mend.over_wirings(rows)["answer"]

    assert answer(0.0, 0.8, 0.1) == "most"
    assert answer(0.0, 0.3, 0.05) == "some"
    assert answer(0.0, 0.3, 0.05, silent_none=True) == "some"
    assert answer(0.0, 0.3, 0.3) == "any"
    assert answer(0.05, 0.05, 0.05) == "no"
    assert answer(0.0, 0.1, 0.0, spread=0.3) == "open"


def test_orders_are_counted_before_and_after_and_the_right_links_are_read():
    a = {p: i for i, p in enumerate(two.NAMES)}
    n = len(mend.ARMS)
    at = mend.ARMS.index(("Y", "second"))
    free = [(at, 0, 1, a[p], 1000 * k + 20 * i) for k in range(8) for i, p in enumerate("AMD")]
    free += [(at, 0, 0, a[p], 1000 * k + 20 * i) for k in range(3) for i, p in enumerate("CNB")]
    link = np.arange(n * 36).reshape(n, 1, 6, 6)
    raw = {"seeds": np.arange(1), "quiet_ms": np.array(60_000), "free": np.array(free)}
    own, mixed = mend.per_minute(raw | {"link_after": link})
    assert own[at, 1, 0].tolist() == [8, 0] and own[at, 0, 0].tolist() == [0, 3]
    assert own.sum() == 11 and mixed.sum() == 0
    got = mend.half_link(raw | {"link_after": link}, [at], 2)[0, 0]
    assert got.tolist() == [link[at, 0, a["M"], a["D"]], link[at, 0, a["N"], a["B"]]]


def test_a_field_is_clean_by_the_measure_of_experiment_2(monkeypatch):
    n = len(mend.ARMS)
    own, mixed = np.zeros((2, n, 2, 2, 2))
    own[:, 1] = [[56, 160], [8, 160]]
    mixed[:, 1] = [2, 6]  # six a minute, but few beside 160; not few beside 8 when it is 5
    mixed[:, 1, 1] = [5, 6]
    monkeypatch.setattr(mend, "per_minute", lambda raw: (own, mixed))
    monkeypatch.setattr(mend, "left", lambda raw: {"to_middle": np.zeros((2, 2, 2))})
    monkeypatch.setattr(mend.two, "held_out", lambda raw: {"usable": True})
    raw = {
        "owner": np.zeros(3),
        "about": np.zeros((n, 2, 2, 3)),
        "poked": np.zeros((2, 2, 4)),
        "link_after": np.zeros((n, 2, 6, 6)),
        "seeds": np.arange(2),
    }
    got = mend.summarise(raw, 0)
    assert got["both_rest"] == 1.0 and got["clean_rest"] == 0.5
