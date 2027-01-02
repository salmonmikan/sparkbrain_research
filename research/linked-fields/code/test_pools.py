"""One pool for all is the field as it was; with pools, a spike quiets only whom it should."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import pools

# isort: split
import alone
import base
import chain
import order

N = base.PHYSICS.n_units
AT = dict(zip(chain.NAMES, (0, 6, 12, 18, 24, 30, 36, 42), strict=True))
SAME = pools.Pools(np.arange(N) % 3, np.ones((3, 3)))


def test_even_pools_teach_and_read_like_the_field_as_it_was():
    taught = [base.stroke(x, AT) for x in ("AM", "CN", "MB")]
    old, new = base.teach(5, 16320, taught)
    learned, grown = pools.teach(5, 16320, taught, SAME)
    assert learned == old and np.array_equal(grown, new)
    a = base.Reader(7, 16320, old, new, 1).read([(base.stroke("A", AT), None)])[0][0]
    b = pools.Reader(7, 16320, old, new, 1, SAME).read([(base.stroke("A", AT), None)])[0][0]
    assert len(a[0]) > 20
    assert all(np.array_equal(x, y) for x, y in zip(a, b, strict=True))


def test_pools_change_the_teaching_and_the_reading():
    taught, own = [base.stroke("AM", AT)], alone.share_out("own", AT, 0)
    old, new = pools.teach(5, 16320, taught, SAME)
    assert pools.teach(5, 16320, taught, own)[0] != old
    a, b = (pools.Reader(7, 16320, old, new, 1, x).read([(None, None)])[0][0] for x in (SAME, own))
    assert len(a[0]) != len(b[0]) or not np.array_equal(a[1], b[1])


def test_only_the_own_field_is_quieted():
    """Strong inhibition from field 0 to field 1 alone: field 1 falls silent, the rest does not."""
    half = np.arange(N) % base.PHYSICS.width >= 24
    f = order.Field(base.PHYSICS, 3, 3000, 16320)
    pools.install()
    f = order.Field(base.PHYSICS, 3, 3000, 16320)
    p = pools.Pools(half, np.array([[0.0, 0.0], [500.0, 0.0]]))
    p.use(order.lib(), f.ptr)
    _, u = f.run(3000)
    count = np.bincount(u, minlength=N)
    assert count[half].sum() < 0.1 * count[~half].sum()


def test_who_quiets_whom():
    for arm in (*alone.ARMS[1:], *alone.MORE):
        p = alone.share_out(arm, AT, 1)
        size = np.bincount(p.pool)
        total = (size[:, None] * p.mix).sum(0) / N  # what one spike gives to all units together
        if arm in ("own", "lot", "pair"):
            assert np.allclose(total, 1)
        if arm in ("own1", "lot1", "weak"):  # as little in all
            assert np.isclose(total[p.pool].mean(), 1 / 8, atol=0.02)
        assert np.allclose(np.diag(p.mix), 1) or arm in ("own", "lot", "pair", "strong2", "weak")
    pair = alone.share_out("pair", AT, 1)
    assert pair.pool[AT["M"]] == pair.pool[AT["N"]] != pair.pool[AT["A"]]
    assert np.array_equal(alone.share_out("own", AT, 1).pool[:48], alone.columns(AT))


def test_small_fields_that_quiet_one_another():
    foe, lot = alone.share_out("foe4", AT, 1), alone.share_out("odd4", AT, 1)
    for x in (foe, lot):
        assert np.array_equal(x.mix, x.mix.T) and ((x.mix == 4).sum(1) == 1).all()
        assert (np.diag(x.mix) == 1 / 8).all()
    for a, b in ("AC", "MN", "BD", "EF"):
        i, j = foe.pool[AT[a]], foe.pool[AT[b]]
        assert foe.mix[i, j] == 4 and lot.mix[i, j] == 1 / 8


def test_late_quieting_lasts_and_gives_the_same_amount():
    """Spikes of field 0 quiet field 1 with the whole amount, however it is spread out."""
    half = np.arange(N) % base.PHYSICS.width >= 24
    pools.install()
    zero, hit = np.zeros((2, 2)), np.array([[0.0, 0.0], [500.0, 0.0]])
    for p in (pools.Pools(half, zero, hit, 30.0), pools.Pools(half, hit, zero, 30.0)):
        f = order.Field(base.PHYSICS, 3, 3000, 16320)
        p.use(order.lib(), f.ptr)
        count = np.bincount(f.run(3000)[1], minlength=N)
        assert count[half].sum() < 0.1 * count[~half].sum()
    plain = pools.Pools(half, hit)  # no late table: the very same field as with an empty one
    f = order.Field(base.PHYSICS, 3, 3000, 16320)
    plain.use(order.lib(), f.ptr)
    assert np.array_equal(np.bincount(f.run(3000)[1], minlength=N), count)
    assert np.isclose((1 - p.keep) * (p.keep ** np.arange(2000)).sum(), 1)


def test_strangers_are_read_from_what_grew():
    """Connections grown A -> M and M -> B spare these pairs; the lot keeps the number of pairs."""
    new = np.array([[AT[a], AT[b], 1.0, 5.0] for a, b in ("AM", "MB", "MB")])
    pairs, i = alone.strangers(new, alone.columns(AT)), chain.NAMES.index
    assert np.array_equal(pairs, pairs.T) and not pairs.diagonal().any()
    assert not pairs[i("A"), i("M")] and not pairs[i("M"), i("B")] and pairs[i("A"), i("B")]
    again = alone.dealt_anew(pairs, 3)
    assert again.sum() == pairs.sum() and not again.diagonal().any()
    mix = alone.share_out("apart1", AT, 0, "Y").mix
    assert mix[i("B"), i("F")] == 1 / 8 and mix[i("B"), i("E")] == 1 == mix[i("B"), i("D")]


def test_the_two_ways_quiet_each_other():
    i = chain.NAMES.index
    for pair, rival, mate in (("X", "F", "E"), ("Y", "E", "F")):
        mix = alone.share_out("side1", AT, 0, pair).mix
        assert np.array_equal(mix, mix.T) and (mix == 1).sum() == 32
        assert mix[i("A"), i(rival)] == 1 and mix[i("A"), i(mate)] == 1 / 8


def test_looking_at_the_field_changes_nothing_and_rivals_come_from_what_grew():
    taught = [base.stroke(x, AT) for x in ("AM", "CN", "AM", "CN")]
    plain = pools.teach(5, 16320, taught, alone.share_out("weak", AT, 0))
    seen: list[int] = []
    looked = pools.teach(
        5, 16320, taught, alone.share_out("weak", AT, 0), lambda new: seen.append(len(new))
    )
    assert looked[0] == plain[0] and np.array_equal(looked[1], plain[1])
    assert len(seen) == 4 and seen[0] == 0 < seen[-1]
    mine = alone.share_out("weak", AT, 0)
    watch = alone.rivals("self4", mine, alone.columns(AT), 0)
    watch(np.zeros((0, 4)))
    assert (mine.mix == 1 / 8).all()  # nothing grew yet: no rivals
    watch(np.array([[AT[a], AT[b], 1.0, 5.0] for a, b in ("AM", "CN")]))
    i = chain.NAMES.index
    assert mine.mix[i("M"), i("N")] == 4 and mine.mix[i("A"), i("M")] == 1 / 8


def test_taught_twice_looks_once_in_between():
    """two/X looks once, after the first whole teaching; new/X teaches an untaught field with it."""
    learned, new, mine = alone.taught_twice("two/link4", AT, 5, "X", 16320)
    once = [base.stroke(x, AT) for x in chain.lessons("turns", "X", 5)]
    first = pools.teach(5, 16320, once, alone.share_out("weak", AT, 5))[1]
    want = alone.found("link4", first, alone.columns(AT), 5).mix
    assert np.array_equal(mine.mix, want) and len(new)
    again = alone.taught_twice("new/link4", AT, 5, "X", 16320)
    assert np.array_equal(again[2].mix, want)
    assert again[0] == pools.teach(5, 16320, once, again[2])[0] != learned
