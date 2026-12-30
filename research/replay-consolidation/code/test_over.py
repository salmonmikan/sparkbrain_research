"""A field woken after a hush gets the noise it would have had, and stays silent until then."""

import ctypes as ct
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import keep
import over
from keep import order

TOP, PHYSICS, MS = 34, order.FieldPhysics(inhibition=2.0), 4000


def test_silence_ends_with_the_same_noise():
    keep.install()
    live, *_ = keep.teach(3, "LMR", TOP, PHYSICS, 2 * MS)
    size = live.lib.sim_ms(live.ptr) + 1
    was, now = np.zeros(size, np.int32), np.zeros(size, np.int32)
    at = [x.ctypes.data_as(ct.c_void_p) for x in (was, now)]
    live.lib.sim_noise(live.ptr, at[0], 0)
    w = live._get()[0]
    keep.hear(live, np.zeros(0), np.zeros(0, np.int32), MS)
    assert (live._get()[0] <= w).all()
    live.lib.sim_noise(live.ptr, at[0], 1)
    live.lib.sim_noise(live.ptr, at[1], 0)
    assert was[-1] > 0 and np.array_equal(was, now)
    assert len(keep.own_spikes(live, MS)[0]) > 0


def test_every_kind_waits_as_long(monkeypatch):
    monkeypatch.setattr(over, "WAIT_S", 2)
    keep.install()
    ends = {}
    for kind in over.KINDS:
        live, *_ = keep.teach(3, "LMR", TOP, PHYSICS, 2000 + over.WAKE_MS)
        start = live.t
        over.wait(live, kind)
        ends[kind] = live.t - start
    assert ends.pop("fresh") == ends.pop("alone") == over.WAKE_MS
    assert set(ends.values()) == {2000 + over.WAKE_MS}
