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


def _touched(tick_ms=None, spares=False, quiet=0, tells="told", again=1.0):
    """The first six seconds of teaching where only directly caused firing teaches."""
    seats.install()
    ref = order.Field(PHYSICS, 0, 1, TOP)
    live = FastLive(PHYSICS, 1_000_003, UsePlasticity(WIDE), 6000 + quiet, TOP)
    grow.use(live, ref.src, ref.dst, ref.w, grow.Growth(most=8), 3)
    live.lib.sim_apart(live.ptr)
    seats.use(live, 0.01, False, 3)
    seats.reopen(live, True, 10_000.0)
    if tick_ms is not None:
        seats.touched(live, tick_ms, 3, spares, tells=tells, again=again)
    born = np.array(live._get()[0])
    live.switch(dataclasses.replace(WIDE, idle=0.0))  # only input teaches
    for events in CYCLES:
        live.inject(events)
        live.run(500)
    live.run(quiet)
    w, use = live._get()[:2]
    return np.array(w), np.array(use), born, seats.teaching(live)


def test_only_direct_firing_teaches():
    wide, narrow = _touched()[1] > 0, _touched(math.inf)[1] > 0
    assert narrow.sum() < 0.2 * wide.sum() and narrow.any()


def test_a_units_own_clock():
    for spares in (False, True):
        w, use, born, _ = _touched(1000.0, spares, quiet=3000)
        later, use_later, *_ = _touched(1000.0, spares, quiet=20_000)
        assert np.array_equal(use, use_later)  # the clock stands still in rest
        assert (w != later).mean() < 0.02  # a unit over its budget is still brought back to it
    by_time = _touched(math.inf, quiet=20_000)[1]
    assert by_time.max() < 0.3 * use.max()
    assert use.max() > _touched(1000.0, quiet=3000)[1].max()  # a link that is used does not age
    assert (w == born)[born > 0].mean() > 0.7  # most links are left as they were born


def test_who_says_what_was_direct():
    told, felt = _touched(1000.0, True), _touched(1000.0, True, tells="felt")
    by_lot = _touched(1000.0, True, tells=told[3])
    assert 0 < told[3] < 0.2 and 0 < felt[3] < 0.2
    assert abs(by_lot[3] - told[3]) < 0.02  # as much teaches, but not the same firings
    same = np.corrcoef(told[1] > 0, felt[1] > 0)[0, 1]
    assert same > 0.5 > np.corrcoef(told[1] > 0, by_lot[1] > 0)[0, 1]


def test_what_is_taught_again_fades_slower(monkeypatch):
    as_before = _touched(30_000.0)
    never = _touched(30_000.0, again=0.0)  # nothing is a minute old: no link was taught anew
    assert np.array_equal(as_before[0], never[0]) and np.array_equal(as_before[1], never[1])
    monkeypatch.setattr(seats, "AGAIN_MS", 400.0)  # now every cycle but the first teaches anew
    slower = _touched(30_000.0, again=0.0)
    moved = [np.abs(w - born).sum() for w, _, born, _ in (as_before, slower)]
    assert moved[1] > 2 * moved[0]  # what was learnt is still in the weights


def test_births_at_rest():
    def grown(awake):
        seats.install()
        ref = order.Field(PHYSICS, 0, 1, TOP)
        live = FastLive(PHYSICS, 1_000_003, UsePlasticity(WIDE), 20_000, TOP)
        grow.use(live, ref.src, ref.dst, ref.w, grow.Growth(most=8), 3)
        live.lib.sim_apart(live.ptr)
        seats.use(live, 0.01, False, 3)
        seats.reopen(live, True, 10_000.0)
        seats.touched(live, 1000.0, 3, awake=awake)
        live.switch(dataclasses.replace(WIDE, idle=1.0))
        live.run(20_000)
        return int(seats.seen(live)[0].sum())

    assert grown(True) > 0 and grown(False) == 0
