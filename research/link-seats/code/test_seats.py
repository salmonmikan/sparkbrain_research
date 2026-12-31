"""Places come back when links fade, never more than there are, and nothing changes without it."""

import dataclasses
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import seats  # noqa: I001
from seats import give, grow, order

import relay
from fast import FastLive
from grown import WIDE
from rule import UsePlasticity

TOP, PHYSICS = 34, order.FieldPhysics(inhibition=2.0)
CYCLES = relay.cycles("LMR", 3, 12)


def _life(module, share=None, lot=False, most=8, quiet=3000):
    """Six seconds of teaching, then the field's own firing."""
    module.install()
    ref = order.Field(PHYSICS, 0, 1, TOP)
    live = FastLive(PHYSICS, 1_000_003, UsePlasticity(WIDE), 6000 + quiet, TOP)
    grow.use(live, ref.src, ref.dst, ref.w, grow.Growth(most=most), 3)
    live.lib.sim_apart(live.ptr)
    if share is not None:
        seats.use(live, share, lot, 3)
    live.switch(dataclasses.replace(WIDE, idle_use=0.1))
    for events in CYCLES:
        live.inject(events)
        live.run(500)
    live.run(quiet)
    return live


def test_without_giving_back_it_is_the_old_field():
    old = _life(give)
    w, use = old._get()[:2]
    same, zero = _life(seats), _life(seats, 0.0)
    for live in (same, zero):
        assert np.array_equal(live._get()[0], w) and np.array_equal(live._get()[1], use)
    births, back, _ = seats.seen(zero)
    assert back == 0 and births.max() == 8


def test_places_come_back():
    for lot in (False, True):
        live = _life(seats, 0.3, lot)
        births, back, _ = seats.seen(live)
        start = np.zeros(live.m)
        live.lib.sim_start(live.ptr, start.ctypes.data_as(seats.ct.c_void_p))
        k = len(live.new)
        there = np.bincount(live.new[start[-k:] > 0, 1].astype(int), minlength=live.n)
        assert back > 10 and births.max() <= 8
        assert np.array_equal(births, there)  # a place is taken by a link that is there
        if not lot:
            assert (live._get()[0][-k:][start[-k:] > 0] >= 0.3 * 0.663 - 1e-9).mean() > 0.95


def test_more_places():
    few, many = (seats.seen(_life(seats, 0.0, most=m))[0] for m in (8, 100))
    assert few.max() == 8 < many.max()
