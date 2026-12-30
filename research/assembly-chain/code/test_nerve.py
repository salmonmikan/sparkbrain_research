"""Growth where input arrives: nothing says which unit was poked."""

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
import nerve
import order
import relay

TOP, PHYSICS = 34, order.FieldPhysics(inhibition=2.0)
CYCLES = relay.cycles("LMR", 3, 10)
G = grow.Growth(need=1.0)


def _taught(gate, g=G, cycles=CYCLES):
    lives = []

    def prepare(live):
        f = order.Field(PHYSICS, 0, 1, TOP)
        grow.use(live, f.src, f.dst, f.w, g, 3)
        gate(live)
        lives.append(live)

    order.train(3, TOP, cycles, PHYSICS, grown.WIDE, prepare)
    return grow.born(lives[0])


def _nerve(**kw):
    kw = {"receptors": PHYSICS.width} | kw
    return lambda live: nerve.use(live, nerve.Nerve(**kw), 3)


def _direct(live):
    caused.use(live, caused.Caused("target", kept=True), 3)


def test_without_nerves_it_is_the_direct_gate():
    nerve.install()
    here = _taught(_direct)
    fast._lib.causes = False  # or caused.install() would keep the library with nerves
    caused.install()
    assert np.array_equal(here, _taught(_direct))


def test_more_lines_and_the_signal_each_narrow_it():
    nerve.install()
    one, two = len(_taught(_nerve())), len(_taught(_nerve(lines=2)))
    alone = len(_taught(_nerve(signal=False)))
    assert len(_taught(_nerve(lines=99))) < two < one < alone


def test_a_signal_that_never_comes_grows_nothing():
    nerve.install()
    assert len(_taught(_nerve(after_ms=1e6), grow.Growth(need=0.01))) == 0


def test_the_signal_opens_only_for_a_stimulus():
    nerve.install()
    silent = [[] for _ in CYCLES]
    g = grow.Growth(need=0.01)
    assert len(_taught(_nerve(), g, silent)) == 0
    assert len(_taught(_nerve(signal=False), g, silent)) > 0


def test_asks_for_its_own_library():
    class Live:
        lib = object()

    with pytest.raises(RuntimeError):
        nerve.use(Live(), nerve.Nerve(), 1)
