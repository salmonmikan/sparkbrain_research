"""Misses: nothing changes until asked for, only silent targets lose, and the lot takes as much."""

import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import amount  # noqa: F401  (first: it puts the shared field code on the path)
import grow
import grown
import miss
import order
import relay
from fast import FastLive
from rule import UsePlasticity

TOP, PHYSICS = 34, order.FieldPhysics(inhibition=2.0)
CYCLES = relay.cycles("LMR", 3, 10)


def _taught(m=None, cycles=CYCLES, rule=grown.WIDE):
    lives = []

    def prepare(live):
        f = order.Field(PHYSICS, 0, 1, TOP)
        grow.use(live, f.src, f.dst, f.w, grow.Growth(), 3)
        if m:
            miss.use(live, m, 3)
        lives.append(live)

    old = order.train(3, TOP, cycles, PHYSICS, rule, prepare)
    return old, grow.born(lives[0]), lives[0]


def _total(got):
    return sum(got[0].values()) + got[1][:, 2].sum()


def test_same_as_growth_alone_until_misses_count():
    grow.install()
    old, new, _ = _taught()
    miss.install()
    for m in (None, miss.Miss(loss=0.0)):
        again = _taught(m)
        assert again[0] == old and np.array_equal(again[1], new)
        assert miss.taken(again[2]) == 0


def test_a_miss_weakens_and_never_turns_a_weight_negative():
    miss.install()
    base = _taught()
    for m in (miss.Miss(0.05), miss.Miss(0.05, lot=True), miss.Miss(1.0, lot=True)):
        got = _taught(m)
        assert miss.taken(got[2]) > 0 and _total(got) < _total(base)
        assert min(got[0].values()) >= 0 and got[1][:, 2].min() >= 0


def test_new_only_spares_the_old_ones():
    """With no growth there is nothing new, so a rule for new ones takes nothing."""
    miss.install()

    def run(new_only):
        lives = []

        def prepare(live):
            f = order.Field(PHYSICS, 0, 1, TOP)
            grow.use(live, f.src, f.dst, f.w, grow.NEVER, 3)
            miss.use(live, miss.Miss(0.1, new_only=new_only), 3)
            lives.append(live)

        order.train(3, TOP, CYCLES, PHYSICS, grown.WIDE, prepare)
        return miss.taken(lives[0])

    assert run(True) == 0 and run(False) > 0


def test_only_targets_that_stayed_silent_lose():
    """Against the firing itself, ms by ms: the weight taken is what the rule says."""
    miss.install()
    # no learning, no forgetting: the only thing that moves a weight is a miss
    rule = replace(order.RULE, eta=0.0, tau_ms=float("inf"), idle=1.0)
    live = FastLive(PHYSICS, 5, UsePlasticity(rule), 1200, TOP)
    f = order.Field(PHYSICS, 0, 1, TOP)
    grow.use(live, f.src, f.dst, f.w, grow.NEVER, 5)
    miss.use(live, miss.Miss(0.03, reach_ms=60.0), 5)
    fired = np.zeros((1200, live.n), bool)
    for ms in range(1200):
        live.run(1)
        fired[ms] = live.counts > 0
    w = live._get()[0]
    old = [i for i in range(len(f.src)) if f.w[i] > 0]
    want = {}
    for i in old:
        s, d = int(f.src[i]), int(f.dst[i])
        n = 0
        for t in np.flatnonzero(fired[: 1200 - 62, s]):
            n += not fired[t + 1 : t + 60, d].any()
        want[s, d] = n
    have = dict(zip(zip(f.src.tolist(), f.dst.tolist(), strict=True), f.w, strict=True))
    k = len(want)
    pairs = sorted(want)
    lost = np.array([np.log(w[j] / have[p]) / np.log(0.97) for j, p in enumerate(pairs)])
    off = np.abs(lost - [want[p] for p in pairs])
    assert k > 500 and lost.max() > 3
    # a target that fires within the same ms, or at the very edge, may be counted either way
    assert np.median(off) < 0.01 and (off < 1.5).mean() > 0.95


def test_asks_for_its_own_library():
    class Live:
        lib = object()

    with pytest.raises(RuntimeError):
        miss.use(Live(), miss.Miss(), 1)
