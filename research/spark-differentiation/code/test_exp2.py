"""Rivals add links and change nothing else; the numbers of experiment 2 find what was put in."""

import numpy as np
import pytest
from exp2 import FIELDS, leaning, lost, per_wiring
from field import Rivals, net


def pairs(w):
    return np.stack([w.src[w.rival], w.dst[w.rival]], 1)


@pytest.mark.parametrize("weight", [-1.0, -3.0])
def test_rivals_only_add_links(weight):
    bare, like, scatter = (net(41, 3.0, None, r) for r in (
        None, Rivals(4, weight), Rivals(4, weight, scatter=True)))  # fmt: skip
    for w in (like, scatter):
        old = np.setdiff1d(np.arange(len(w.src)), w.rival)
        for name in ("src", "dst", "w"):
            assert np.array_equal(getattr(w, name)[old], getattr(bare, name))
        assert np.all(w.w[w.rival] == weight)
        both = {tuple(p) for p in pairs(w).tolist()}
        assert all((b, a) in both and a != b for a, b in both)  # they quiet each other
    count = [sorted(np.bincount(pairs(w)[:, 1])[np.bincount(pairs(w)[:, 1]) > 0].tolist())
             for w in (like, scatter)]  # fmt: skip
    assert count[0] == count[1]  # the same net of links, over other units


def test_lost_reads_the_place_the_group_was_chosen_for():
    row = ["none", 1, "life", "left", "L", 0, "L", 0, "end",
           10.0, 6.0, 7.0, 5.0, 20.0, 9.0, 12.0, 8.0]  # fmt: skip
    assert lost([row]) == (3.0, 10.0)
    assert lost([row], "other") == (1.0, 6.0)
    assert lost([row], window=150) == (8.0, 20.0)


def test_leaning_counts_only_the_life_the_group_was_chosen_for():
    rng, got, cuts, seeds = np.random.default_rng(0), {}, [], [0, 1]
    for name in FIELDS:
        for s in seeds:
            for x, y, place in (("L", "R", "left"), ("R", "L", "right")):
                roles = rng.standard_normal((30, 12))
                got[name, 1, s, x] = {"first": roles, "second": roles, "meta": [5.0, 5.0, 9.0]}
                cut = [("life", x, t, when, (4.0 if when == "end" else 2.0) if t == s else 1.0)
                       for t in seeds for when in ("end", "rested")]  # fmt: skip
                cut += [("took", x, s, "end", 3.0), ("took", y, s, "end", 2.0),
                        ("match", x, s, "end", 0.5)]  # fmt: skip
                for kind, there, t, when, gone in cut:
                    row = [10.0, 10.0, 10 - gone, 10 - gone] * 2
                    cuts.append([name, 1, kind, place, x, s, there, t, when, *row])
    m = leaning({1: per_wiring(got, cuts, 1, seeds)})
    assert m["leans_life_none"] == pytest.approx(0.3)
    assert m["leans_life_rested_none"] == pytest.approx(0.1)
    assert m["leans_world_none"] == pytest.approx(0.1)
    assert m["leans_match_none"] == pytest.approx(0.25)
