"""New connections only where too little arrives, and what experiment 16 does with it."""

import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import amount  # noqa: F401  (first: it puts the shared field code on the path)
import closing
import far
import fast
import felt
import grow
import grown
import lack
import order
import relay
import two

TOP, PHYSICS = 34, order.FieldPhysics(inhibition=2.0)
CYCLES = relay.cycles("LMR", 3, 10)
G = grow.Growth(need=1.0, most=60)


def _taught(c, g=G, cycles=CYCLES, wrap=None):
    lives = []

    def prepare(live):
        f = order.Field(PHYSICS, 0, 1, TOP)
        grow.use(live, f.src, f.dst, f.w, g, 3)
        closing.Gate.use(live, c, 3)
        lives.append(live)
        if wrap:
            wrap(live)

    learned = order.train(3, TOP, cycles, PHYSICS, grown.WIDE, prepare)
    return learned, grow.born(lives[0])


def test_the_old_rules_are_unchanged_on_this_library():
    growth, two_ = felt.RULES["two"]
    lack.install()
    here = _taught(two_, growth)
    fast._lib.lacks = fast._lib.nerves = fast._lib.causes = False
    felt.Gate.install()
    there = _taught(two_, growth)
    lack.install()
    assert here[0] == there[0] and np.array_equal(here[1], there[1]) and len(here[1])


def test_grows_only_as_long_as_something_is_missing():
    lack.install()
    n = [len(_taught(lack.Lack(goal=g))[1]) for g in (0.0, 0.5, 2.0, math.inf)]
    assert n[0] == 0 and n[0] < n[1] < n[2] < n[3]


def test_no_more_than_most_and_nothing_twice():
    lack.install()
    _, new = _taught(lack.Lack(goal=math.inf), grow.Growth(need=1.0, most=5))
    pairs = [tuple(p) for p in new[:, :2].astype(int)]
    assert len(set(pairs)) == len(pairs) and all(s != t for s, t in pairs)
    assert np.bincount(new[:, 1].astype(int)).max() == 5


def test_nothing_grows_without_a_stimulus():
    lack.install()
    assert len(_taught(lack.Lack(), cycles=[[] for _ in CYCLES])[1]) == 0


def test_sources_fired_in_the_span():
    lack.install()
    assert len(_taught(lack.Lack(gap_ms=G.reach_ms + 1))[1]) == 0


def test_asks_for_its_own_library():
    class Live:
        lib = object()

    with pytest.raises(RuntimeError):
        lack.use(Live(), lack.Lack(), 1)


def test_watching_the_teaching_changes_nothing_and_help_makes_them_fire():
    lack.install()
    places = {p: range(r, r + 4) for p, r in (("a", 2), ("b", 7), ("c", 12))}
    cycles = [
        [(40 * i, r, c) for i, p in enumerate(places) for _, r, c in order.poke(places[p])]
        for _ in range(5)
    ]
    groups = {p: np.arange(40 + 9 * i, 45 + 9 * i) for i, p in enumerate(places)}
    seen = {}

    def wrap(name, extra):
        def go(live):
            seen[name] = closing.attend(live, places, extra)

        return go

    plain = _taught(lack.Lack(), cycles=cycles)
    watched = _taught(lack.Lack(), cycles=cycles, wrap=wrap("watched", {}))
    assert plain[0] == watched[0] and np.array_equal(plain[1], watched[1])
    helped = _taught(lack.Lack(), cycles=cycles, wrap=wrap("helped", groups))
    assert not np.array_equal(plain[1], helped[1])
    assert len(seen["watched"]) == len(cycles)
    assert seen["watched"][0][0] == {"a": 0, "b": 40, "c": 80}
    # the first round: later the inhibition and fatigue of this small field get in the way
    low, high = (closing.fired(seen[k][:1], groups, "a") for k in ("watched", "helped"))
    assert high == 1 and low <= 0.5


def test_as_many_others_of_the_same_sort_from_outside():
    n = two.WIDTH * 8
    exciting = (np.arange(n) % 5 > 0).astype(int)
    groups = {p: np.arange(60 + 10 * i, 68 + 10 * i) for i, p in enumerate(far.NAMES)}
    rng = np.random.default_rng(0)
    assert closing.helpers("lack", groups, exciting, rng) == {}
    assert closing.helpers("helped", groups, exciting, rng) is groups
    got = closing.helpers("others", groups, exciting, rng)
    for p, g in groups.items():
        assert len(set(got[p])) == len(g) and exciting[got[p]].sum() == exciting[g].sum()
        assert got[p].min() >= two.WIDTH
        assert not np.isin(got[p], np.concatenate(list(groups.values()))).any()


def test_the_verdict_needs_enough_wirings():
    def row(i, further, end, always=2.0):
        s = i / 1000
        r = {"fills": [0.5 + s, 0, 0], "fills_end": [0.1 + s, 0, 0], "least_way_lack": 0.04 + s}
        r |= {"order_end": [0.1 + s, 0, 0], "lacking": [2 - always + s / 10, 0, 0]}
        r |= {"silent": [s - 0.6, 0, 0], "runaway_lack": 0, "new_lack": 10.0}
        return r | {"passes_further": i < further, "passes_end": i < end}

    out = closing.over_wirings([row(i, 24, 23) for i in range(32)])
    v = out["verdict"]
    assert v["general_further"] and not v["general_end"] and v["fills"]["more"]
    assert v["lacking"]["level"] and v["silent"]["less"] and out["both_ways_lack"] == 22
    v = closing.over_wirings([row(i, 23, 24, always=1.0) for i in range(32)])["verdict"]
    assert not v["general_further"] and v["general_end"] and v["lacking"]["more"]
