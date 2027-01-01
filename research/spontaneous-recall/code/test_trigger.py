"""The noise is switched and nothing else, and a poke's run is counted as the plan says."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import trigger
from recall import order

TOP, PHYSICS = 34, order.FieldPhysics(inhibition=2.0)


def test_only_the_noise_changes():
    s, p = trigger.SETTLE_MS, trigger.PHASE_MS
    f = order.Field(PHYSICS, 5, s + 3 * p, TOP)
    ptr, _, times = drawn = f.noise
    f.run(s)
    cut = trigger.thinned(drawn, trigger.kept("switch", times, 5))
    assert len(cut[0]) == len(ptr) and cut[0][-1] == len(cut[1]) == len(cut[2])
    assert cut[0][s + p] == cut[0][s + 2 * p]  # no kick in the silent phase
    assert np.array_equal(cut[2][cut[2] >= s + 2 * p], times[times >= s + 2 * p])
    for ms in (0, s, s + 2 * p + 7, s + 3 * p - 1):  # each kick still sits in its own ms
        assert (np.floor(cut[2][cut[0][ms] : cut[0][ms + 1]]) == ms).all()
    # until the noise stops, the field fires as if nobody had touched it
    as_it_was, switched = f.branch(), f.branch()
    switched.use_noise(cut)
    for a, b in zip(as_it_was.run(p), switched.run(p), strict=True):
        assert np.array_equal(a, b) and len(a)
    late = switched.run(p)[0]
    assert len(late) == 0 or late.max() < s + p + p / 2
    assert len(switched.run(p)[0]) > 100


def test_half_drops_about_half_by_lot():
    times = np.sort(np.random.default_rng(0).random(20_000) * 2 * trigger.SETTLE_MS)
    keep = trigger.kept("half", times, 1)
    assert keep[times < trigger.SETTLE_MS].all()
    assert abs(keep[times >= trigger.SETTLE_MS].mean() - 0.5) < 0.03
    assert not trigger.kept("silent", times, 1)[times >= trigger.SETTLE_MS].any()
    assert trigger.kept("noisy", times, 1).all()


def test_through():
    first = trigger.SKIP_MS  # the first poke on the left; the next on the left is 2 s later
    at = {k: np.array(v, int) for k, v in {"L": [5], "M": [45], "R": [90]}.items()}
    at = {k: v + first for k, v in at.items()}
    n = trigger.POKES // 2
    assert trigger.through(at, ("L", "M", "R")) == [1 / n, 1 / n]
    assert trigger.through(at, ("R", "M", "L")) == [0, 0]
    assert trigger.through(at | {"M": at["R"] + 1}, ("L", "M", "R")) == [1 / n, 0]
    assert trigger.through(at | {"L": at["L"] + 50}, ("L", "M", "R")) == [0, 0]  # too late
