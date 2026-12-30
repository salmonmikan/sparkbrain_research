"""Causes: counting them changes nothing, and the gate lets through only what it says."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import amount  # noqa: F401  (first: it puts the shared field code on the path)
import caused
import grow
import grown
import order
import relay

TOP, PHYSICS = 34, order.FieldPhysics(inhibition=2.0)
CYCLES = relay.cycles("LMR", 3, 10)
GROW = grow.Growth()
NEITHER, TARGET, SOURCE, BOTH = range(4)


def _taught(c=None, g=GROW, cycles=CYCLES):
    lives = []

    def prepare(live):
        f = order.Field(PHYSICS, 0, 1, TOP)
        grow.use(live, f.src, f.dst, f.w, g, 3)
        if c:
            caused.use(live, c, 3)
        lives.append(live)

    old = order.train(3, TOP, cycles, PHYSICS, grown.WIDE, prepare)
    return old, grow.born(lives[0]), lives[0]


def _struck():
    """Poked receptors, and the units they reach over a connection there from the start."""
    f = order.Field(PHYSICS, 0, 1, TOP)
    poked = {int(f.receptors[r]) for c in CYCLES for _, r, _ in c}
    first = np.isin(f.src, list(poked)) & (f.w > 0)
    return poked, poked | set(f.dst[first].tolist())


def test_same_as_growth_alone_when_every_pair_counts():
    grow.install()
    old, new, _ = _taught()
    caused.install()
    for c in (None, caused.Caused("all"), caused.Caused("all", share=1.0)):
        again = _taught(c)
        assert again[0] == old and np.array_equal(again[1], new)
    tally = caused.tally(again[2])
    assert len(tally) == len(new) and tally.sum(1).min() >= grow.Growth().need - 1e-9


@pytest.mark.parametrize(
    ("which", "shut"),
    [
        ("target", (NEITHER, SOURCE)),
        ("source", (NEITHER, TARGET)),
        ("both", (NEITHER, TARGET, SOURCE)),
    ],
)
def test_only_the_asked_firing_counts(which, shut):
    caused.install()
    _, new, live = _taught(caused.Caused(which), grow.Growth(need=1.0))
    tally = caused.tally(live)
    assert len(new) > 0 and tally[:, list(shut)].sum() == 0 and tally.sum() > 0
    _, reached = _struck()
    if which in ("target", "both"):
        assert set(new[:, 1].astype(int)) <= reached
    if which in ("source", "both"):
        assert set(new[:, 0].astype(int)) <= reached


def test_a_poke_is_remembered_when_the_receptor_fires_again():
    caused.install()
    seen = []
    for kept in (False, True):
        _, new, live = _taught(caused.Caused("target", kept=kept), grow.Growth(need=1.0))
        tally = caused.tally(live)
        assert tally[:, [NEITHER, SOURCE]].sum() == 0
        assert set(new[:, 1].astype(int)) <= _struck()[1]
        seen.append(len(new))
    assert seen[0] < seen[1]


def test_nothing_grows_without_a_stimulus():
    caused.install()
    quiet = [[] for _ in CYCLES]
    g = grow.Growth(need=0.01)  # idle counts are 0.01 each
    assert len(_taught(caused.Caused("target"), g, quiet)[1]) == 0
    assert len(_taught(caused.Caused("all"), g, quiet)[1]) > 0


def test_a_smaller_share_grows_less():
    caused.install()
    g = grow.Growth(need=1.0)
    many = [len(_taught(caused.Caused("all", share=x), g)[1]) for x in (0.0, 0.001, 0.1)]
    assert many[0] == 0 < many[1] < many[2]


def test_asks_for_its_own_library():
    class Live:
        lib = object()

    with pytest.raises(RuntimeError):
        caused.use(Live(), caused.Caused(), 1)
