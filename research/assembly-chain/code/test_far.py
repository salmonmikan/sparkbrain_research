"""Experiment 14: how far a chain runs, and how it is judged."""

import sys
from multiprocessing import get_context
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import far
import two


@pytest.fixture
def six(monkeypatch):
    for name in ("NAMES", "STEPS", "RUN_MS"):
        monkeypatch.setattr(two, name, getattr(two, name))
    far.set_up()


def slow(on, path):
    """The same as far.length, one moment at a time."""
    out = []
    for trial in on:
        t = [x for x in np.flatnonzero(trial[path[0]]) if x < 20][:1]
        n = int(bool(t))
        for p in path[1:]:
            t = [x for x in np.flatnonzero(trial[p]) if any(1 <= x - y <= 40 for y in t)]
            n += bool(t)
        out.append(n)
    return out


def test_length_counts_places_in_order_without_a_gap():
    on = np.zeros((5, 4, 300), bool)
    for trial, times in enumerate(
        ((5, 30, 70, 110), (5, 46, 60, 80), (25, 30, 40, 50), (5, 5, 20, 30), (5, 45, 85, 86))
    ):
        on[trial, range(4), times] = True
    assert far.length(on, [0, 1, 2, 3]).tolist() == [4, 1, 0, 1, 4]
    assert far.length(on, [3, 2, 1, 0]).tolist() == [0] * 5


def test_length_matches_the_slow_way():
    on = np.random.default_rng(0).random((200, 6, 300)) < 0.012
    path = [3, 1, 5, 0, 2, 4]
    got = far.length(on, path).tolist()
    assert got == slow(on, path) and set(got) >= {0, 1, 2, 3, 6}


def test_teaching_goes_forwards_backwards_or_in_a_new_order_each_time(six):
    places = {p: range(8 * i, 8 * i + 4) for i, p in enumerate(far.NAMES)}

    def firsts(arm):
        return [[r for _, r, _ in c][::4] for c in far.cycles(arm, 1, places)]

    fwd, rev, shuf = (firsts(a) for a in far.ARMS)
    assert len(fwd) == two.CYCLES and all(x == fwd[0] for x in fwd)
    assert rev[0] == fwd[0][::-1]
    assert len({tuple(x) for x in shuf}) > 10 and all(sorted(x) == sorted(fwd[0]) for x in shuf)


def test_events_later_than_255_ms_are_kept(six):
    rows = np.array([[1, 0, 290, 3]])
    got = far.pack([(rows, np.zeros((1, 2)), np.zeros((0, 4)))], 1)
    assert got["events"][0].tolist() == [0, 0, 1, 0, 290, 3]


def test_running_further_is_not_running_to_the_end():
    def row(i):
        s = i / 1000
        r = {"late_before": [0.6 + s, 0, 0]}
        for kind, long in (("none", 1.8), ("two", 2.2)):
            r[f"length_taught_{kind}"] = [long + s, 0, 0]
            r |= {
                f"late_{w}_{kind}": [v + s, 0, 0] for w, v in (("taught", 0.6), ("shuffled", 0.5))
            }
            r |= {f"further_{k}_{kind}": [0.9 + s, 0, 0] for k in far.AGAINST}
            r |= {f"end_{k}_{kind}": [0.05 + s, 0, 0] for k in far.AGAINST}
            r |= {f"passes_further_{kind}": i < 24, f"passes_end_{kind}": i < 23}
        return r

    v = far.over_wirings([row(i) for i in range(32)])["verdict"]
    assert v["general_further_two"] and not v["general_end_two"]
    assert v["rule"]["more"] and v["trace_shuffled"]["more"]
    assert v["trace_before"] == {"more": False, "less": False, "level": True}


def test_workers_get_the_same_setup_when_they_start_from_nothing(six):
    with get_context("spawn").Pool(1, initializer=far.set_up) as pool:
        assert pool.apply(eval, ("__import__('two').RUN_MS",)) == far.RUN_MS
        assert pool.apply(eval, ("__import__('two').NAMES",)) == far.NAMES
