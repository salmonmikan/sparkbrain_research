"""Places come back when links fade, never more than there are, and nothing changes without it."""

import dataclasses
import math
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


def _home(home, use_tau, quiet, hold_tau=math.inf):
    """Three seconds of teaching in a field that forgets as ``reopen`` says, then nothing."""
    seats.install()
    ref = order.Field(PHYSICS, 0, 1, TOP)
    live = FastLive(PHYSICS, 1_000_003, UsePlasticity(WIDE), 3000 + quiet, TOP)
    grow.use(live, ref.src, ref.dst, ref.w, grow.Growth(), 3)
    live.lib.sim_apart(live.ptr)
    seats.use(live, 0.01, False, 3)
    seats.reopen(live, home, use_tau, hold_tau)
    live.switch(dataclasses.replace(WIDE, idle_use=0.0))
    for events in CYCLES[:6]:
        live.inject(events)
        live.run(500)
    live.run(quiet)
    start = np.zeros(live.m)
    live.lib.sim_start(live.ptr, start.ctypes.data_as(seats.ct.c_void_p))
    return live, start[live.pick], len(live.pick) - len(live.new)


def test_fading_home():
    """Left alone: born links go back to their first weight, grown ones to 0, the use to 0."""

    def life(*how):
        live, start, old = _home(*how)
        return live._get()[0], live._get()[1], start, old

    w, use, start, old = life(True, 1000.0, 0)
    moved = np.abs(w[:old] - start[:old]).mean()
    assert use.max() > 0.5 and moved > 0
    for home in (False, True):
        w2, use2, start, old = life(home, 1000.0, 60_000)
        gone = np.abs(w2[:old] - start[:old]).mean()
        assert use2.max() < use.max()
        assert (gone < moved) if home else (gone > moved)


def test_two_fadings():
    """The use can stay, and slow the fading, while it no longer holds the ground."""
    for hold_tau in (math.inf, 1000.0):
        live, *_ = _home(True, math.inf, 20_000, hold_tau)
        use, held = live._get()[1], seats.held(live)
        assert use.max() > 0.5
        assert np.allclose(held, use) if hold_tau == math.inf else held.max() < 1e-3
