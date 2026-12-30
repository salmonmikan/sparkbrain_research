"""The gate opens for the whole field, only right after an arrival, and closes again."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import amount  # noqa: F401  (first: it puts the shared field code on the path)
import caused
import fast
import grow
import grown
import moment
import order
import relay

TOP, PHYSICS = 34, order.FieldPhysics(inhibition=2.0)
CYCLES = relay.cycles("LMR", 3, 10)


def _taught(gate, g, cycles=CYCLES):
    lives = []

    def prepare(live):
        f = order.Field(PHYSICS, 0, 1, TOP)
        grow.use(live, f.src, f.dst, f.w, g, 3)
        gate(live)
        lives.append(live)

    order.train(3, TOP, cycles, PHYSICS, grown.WIDE, prepare)
    return grow.born(lives[0])


def _moment(**kw):
    return lambda live: moment.use(live, moment.Moment(**kw), 3)


def _all(live):
    caused.use(live, caused.Caused("all"), 3)


def _direct(live):
    caused.use(live, caused.Caused("target"), 3)


def test_a_moment_that_never_comes_grows_nothing():
    moment.install()
    assert len(_taught(_moment(after_ms=1e6), grow.Growth(need=0.01))) == 0


def test_wider_than_the_direct_gate_and_narrower_than_none():
    g = grow.Growth(need=1.0)
    moment.install()
    some = len(_taught(_moment(open_ms=10.0), g))
    assert len(_taught(_direct, g)) < some < len(_taught(_all, g))


def test_without_moments_it_is_the_direct_gate():
    g = grow.Growth(need=1.0)
    moment.install()
    here = _taught(_direct, g)
    fast._lib.causes = False  # or caused.install() would keep the library with moments
    caused.install()
    assert np.array_equal(here, _taught(_direct, g))


def test_nothing_grows_without_an_arrival():
    moment.install()
    assert len(_taught(_moment(), grow.Growth(need=0.01), [[] for _ in CYCLES])) == 0


def test_asks_for_its_own_library():
    class Live:
        lib = object()

    with pytest.raises(RuntimeError):
        moment.use(Live(), moment.Moment(), 1)
