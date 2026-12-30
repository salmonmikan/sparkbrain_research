"""The 20 minutes heard again are the 20 minutes lived, and counting use changes only the use."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import dataclasses

import harden
import keep
from keep import order

TOP, PHYSICS, MS = 34, order.FieldPhysics(inhibition=2.0), 4000


def test_counting_use_teaches_the_same_and_fades_slower():
    keep.install()
    live, *_ = keep.teach(3, "LMR", TOP, PHYSICS, MS)
    t, u = keep.own_spikes(live, MS)
    w, use, *_ = live._get()
    got = []
    for much in (0.0, harden.IDLE_USE):
        same, *_ = keep.teach(3, "LMR", TOP, PHYSICS, MS)
        same.switch(dataclasses.replace(harden.WIDE, idle_use=much))
        keep.hear(same, t, u, MS)
        got.append(same._get()[:2])
    assert np.array_equal(got[0][0], w) and np.array_equal(got[0][1], use)
    assert (got[1][1] >= use).all() and (got[1][1] > use).any()


def test_use_of_reads_the_right_connections():
    keep.install()
    live, *_ = keep.teach(3, "LMR", TOP, PHYSICS, MS)
    owner = np.repeat(np.arange(-1, 7), 16)[: live.n]
    seen = harden.use_of(live, TOP, PHYSICS, owner, [0, 1, 2])
    old, new = keep.learned(live, TOP, PHYSICS)
    ends = np.array([*old, *live.new.tolist()])
    assert len(ends) == len(live._get()[1]) and len(seen) == 3 and min(seen) >= 0
    weights = live._get()[0]
    for s, t, w, _ in new[:20]:  # the order of the new ones is the one of live.new
        k = np.flatnonzero((ends[:, 0] == s) & (ends[:, 1] == t))
        assert len(k) == 1 and weights[k[0]] == w


def test_put_use_changes_only_the_use():
    keep.install()
    live, *_ = keep.teach(3, "LMR", TOP, PHYSICS, MS)
    w, use, *_ = live._get()
    harden.put_use(live, use[::-1])
    assert np.array_equal(live._get()[0], w) and np.array_equal(live._get()[1], use[::-1])
