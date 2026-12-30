"""Experiment 15: what is put in by hand, and how it is judged."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import fill

A, B, C, REST = (np.arange(i, i + 5) for i in (0, 5, 10, 15))
W = 0.663


def field(rng):
    """Twenty exciting units; the old connections, some grown ones, and none twice."""
    pairs = [(s, t) for s in range(20) for t in range(20) if s != t]
    pick = [pairs[i] for i in rng.permutation(len(pairs))[:120]]
    learned = {p: float(rng.uniform(0, 0.8)) for p in pick[:90]}
    new = np.array([(*p, float(rng.uniform(0, 0.8)), 2.0) for p in pick[90:]])
    return learned, new


def given(have, a, t):
    return have[np.isin(have[:, 0], a) & (have[:, 1] == t), 2].sum()


def test_filling_gives_every_unit_enough_and_never_doubles_a_connection():
    learned, new = field(np.random.default_rng(1))
    old, more, n = fill.change("added", learned, new, [A, B, C], np.random.default_rng(0), 48)
    have = fill.links(old, more)
    assert old == learned and len(more) == len(new) + n and n > 0
    pairs = [tuple(x) for x in have[:, :2].astype(int)]
    assert len(set(pairs)) == len(pairs) and all(s != t for s, t in pairs)
    for a, b in ((A, B), (B, C)):
        for t in b:
            all_there = all((s, t) in set(pairs) for s in a)
            assert given(have, a, t) >= fill.GOAL or all_there


def test_making_room_keeps_what_every_unit_gets_in_all():
    learned, new = field(np.random.default_rng(2))
    before = fill.links(learned, new)
    for kind in ("filled", "elsewhere", "backward"):
        rng = np.random.default_rng(0)
        old, more, n = fill.change(kind, learned, new, [A, B, C], rng, 48)
        after = fill.links(old, more)
        assert n > 0 and len(after) == len(before) + n
        for t in range(20):
            assert np.isclose(given(after, range(20), t), given(before, range(20), t))
        put = more[len(new) :, :2].astype(int)
        froms = {(int(s) // 5, int(t) // 5) for s, t in put}
        want = {
            "filled": {(0, 1), (1, 2)},
            "elsewhere": {(3, 1), (3, 2)},
            "backward": {(1, 0), (2, 1)},
        }
        assert froms == want[kind]


def test_nothing_is_put_in_where_enough_is_there():
    learned = {(int(s), int(t)): 1.0 for s in A for t in B}
    none = np.zeros((0, 4))
    old, more, n = fill.change("filled", learned, none, [A, B], np.random.default_rng(0), 48)
    assert n == 0 and old == learned and not len(more)
    assert fill.passed_on(fill.links(learned, none), [A, B]) == [5.0]


def test_ranks_share_equal_places():
    x = np.array([1.0, 2.0, 2.0, 4.0])
    assert np.isclose(fill.ranks_agree(x, x**3), 1) and np.isclose(fill.ranks_agree(x, -x), -1)
    assert fill.ranks_agree(x, np.ones(4)) == 0


def test_the_cause_needs_all_three_comparisons():
    def row(i, low="none", cause=24, end=20):
        s = i / 1000
        r = {f"end_{k}": [(-0.01 if k == low else 0.2) + s / 10, 0, 0] for k in fill.AGAINST}
        r |= {"steps_learned": 0.4 + s, "length_learned": [2 + s, 0, 0]}
        r |= {"length_source": [2.4 + 2 * s, 0, 0], "least_way_filled": 0.04 + s}
        return r | {"passes_cause": i < cause, "passes_end": i < end}

    out = fill.over_wirings([row(i) for i in range(32)])
    v = out["verdict"]
    assert v["cause"] and v["general_cause"] and not v["general_end"]
    assert v["steps"] and v["rule"]["more"] and out["both_ways_filled"] == 22
    v = fill.over_wirings([row(i, low="backward") for i in range(32)])["verdict"]
    assert not v["cause"] and not v["general_cause"]
