"""The stopped poke fires only itself, and chance does not count as a change."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import reaction
from recall import order

PHYSICS = order.FieldPhysics(inhibition=2.0)


def field(total=3000):
    f = order.Field(PHYSICS, 5, total, 34)
    f.run(500)
    return f


def test_stopped_poke_reaches_nobody_and_links_come_back():
    f = field()
    f.use_noise((np.zeros(f.total_ms + 1, np.int32), np.zeros(0, np.int32), np.zeros(0)))
    f.run(400)  # everything still on its way has arrived
    first = order.poke(order.PLACES["L"])
    poked = np.array([f.receptors[r] for _, r, _ in first])
    g, whole = f.branch(), f.branch()
    g.cut(~np.isin(f.src, poked))
    for x in (g, whole):
        x.inject(first)
    assert set(g.run(reaction.CUT_MS)[1]) <= set(poked)
    assert set(whole.run(reaction.CUT_MS)[1]) - set(poked)
    g.cut(np.ones(len(f.w), bool))
    g.run(300)
    g.inject(first)
    assert set(g.run(reaction.CUT_MS)[1]) - set(poked)  # the links work again


def test_answers_subtracts_what_fires_anyway():
    f = field()
    out, ran = reaction.answers(f, "LMR", order.PLACES)
    assert out.shape == (4, len(reaction.DELAYS), 3, 2, f.n)
    # by hand: the field at rest, the middle poked after 200 ms
    g = f.branch()
    g.run(200)
    with_it, without = g.branch(), g.branch()
    with_it.inject(order.poke(order.PLACES["M"]))
    n = []
    for h in (with_it, without):
        t, u = h.run(reaction.SEE_MS)
        n.append(np.bincount(u[t - g.t < 50], minlength=f.n))
    assert np.array_equal(out[2, 1, 1, 0], n[0] - n[1])
    assert ran[0].sum() > ran[1].sum()  # the poke is followed by more than its own spikes
    t, u = f.branch().run(reaction.SEE_MS)
    assert np.array_equal(ran[2], np.bincount(u, minlength=f.n))


def test_size_is_zero_for_chance_and_right_for_a_change():
    rng = np.random.default_rng(0)
    noise = rng.normal(size=(400, 2, 5, 3, 2, 128))
    assert abs(reaction.size(noise).mean()) < 1.5
    noise[:, :, 0] += 0.5
    got = reaction.size(noise).mean(0)
    assert abs(got[0] - 0.25 * 3 * 2 * 128) < 6 and abs(got[1:]).max() < 6


def test_halves_take_the_chain_out_of_single_pokes():
    rng = np.random.default_rng(1)
    x = rng.integers(-3, 4, (1, 2, 2, reaction.REPS, 4, 5, 3, 2, 8)).astype(np.int8)
    changed, rest = reaction.halves(x)
    assert changed.shape == (1, 2, 2, 2, 5, 3, 2, 8)
    half = reaction.REPS // 2
    one = x[0, 1, 0, half:].astype(int).mean(0)  # second half, one life and path
    assert np.allclose(changed[0, 1, 0, 1], one[0] - one[1] - one[2] + one[3])
    assert np.allclose(rest[0, 1, 0, 1], one[2])
