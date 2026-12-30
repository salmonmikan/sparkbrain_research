"""The two-order fields are those of assembly-chain experiment 9, nothing comes in afterwards,
and runs are read from the right places."""

from dataclasses import replace

import numpy as np
import two_recall
from recall import grow, order
from two_recall import two

TOP, AT = 320, {"A": 2, "M": 19, "B": 39, "C": 33, "N": 25, "D": 8}
PLACES = {p: range(s, s + two.SIZE) for p, s in AT.items()}


def test_same_field_as_experiment_9():
    live, old, new = two_recall.teach(3, "X", TOP, PLACES, 0)
    ref, lives, g = order.Field(two_recall.PHYSICS, 0, 1, TOP), [], two.GROWTH["grow"]

    def prepare(field):
        grow.use(field, ref.src, ref.dst, ref.w, g, 3, two.WIDTH)
        lives.append(field)

    taught = two.cycles("separate", "X", 3, PLACES)
    rule = replace(order.RULE, window_ms=g.reach_ms)
    assert order.train(3, TOP, taught, two_recall.PHYSICS, rule, prepare) == old
    assert np.array_equal(grow.born(lives[0]), new) and len(new) > 100
    assert live.t == live.total_ms  # no time left for any input


def test_slots():
    def poked(arm):
        return [
            sorted({(ms, c - c % 1) for ms, _, c in s}) for s in two_recall.cycles(arm, 3, PLACES)
        ]

    both, one, other = (two_recall.cycles(a, 3, PLACES) for a in ("X", "only_A", "only_C"))
    assert len(both) == len(one) == len(other) == 2 * two.CYCLES
    assert sum(map(bool, one)) == sum(map(bool, other)) == two.CYCLES
    assert [a or c for a, c in zip(one, other, strict=True)] == both
    assert both == two.cycles("separate", "X", 3, PLACES)
    assert not any(two_recall.cycles("none", 3, PLACES))
    # shuffled: the same three places in every slot, in another order
    for a, b in zip(both, two_recall.cycles("shuffled_X", 3, PLACES), strict=True):
        assert sorted(x[1] for x in a) == sorted(x[1] for x in b)
    assert two_recall.cycles("shuffled_X", 3, PLACES) != both


def test_on_path():
    new = np.array([[3, 20, 1, 1], [20, 3, 1, 1], [3 + 48, 40, 1, 1], [3, 9, 1, 1], [34, 9, 1, 1]])
    assert two_recall.on_path(new, "X", PLACES).tolist() == [True, False, True, False, True]
    assert two_recall.on_path(new, "Y", PLACES).tolist() == [True, False, False, True, False]


def test_runs_are_read_from_the_right_places():
    """In one X field A-M-B runs six times and C-N-B once; in one Y field both orders run."""
    names, n = two.NAMES, 2
    x = [
        (0, 0, 0, names.index(p), 1000 * k + 20 * i) for k in range(6) for i, p in enumerate("AMB")
    ]
    x += [(0, 0, 0, names.index(p), 9000 + 20 * i) for i, p in enumerate("CNB")]
    x += [
        (1, 1, 0, names.index(p), 1000 * k + 300 * s + 20 * i)
        for k in range(8)
        for s, o in enumerate(("AMD", "CNB"))
        for i, p in enumerate(o)
    ]
    raw = {"seeds": np.arange(n), "quiet_ms": np.array(60_000), "onsets": np.array(x)}
    run = two_recall.per_minute(raw)["run"]
    assert run[0, 0, 0].tolist() == [6, 0, 0, 1, 0, 0, 0, 0]
    assert run[1, 0, 1].tolist() == [0, 0, 8, 8, 0, 0, 0, 0]
    assert run.sum() == 23
    one, both = two_recall.fields(run[0, 0], "X"), two_recall.fields(run[1, 0], "Y")
    assert one["up"].tolist() == [0.5, 0] and not one["both"].any() and one["any"][0]
    assert both["both_clean"].tolist() == [False, True] and both["mixed"].sum() == 0
    swapped = two_recall.fields(run[1, 0], "X")  # read as X, the same runs are mixed ones
    assert swapped["mixed_up"].tolist() == [0, 1] and swapped["up"].sum() == 0


def test_many_mixed_runs_are_not_clean():
    run = np.array([[10, 10, 5, 6, 0, 0, 0, 0]])
    got = two_recall.fields(run, "X")
    assert got["both"][0] and got["clean"][0] == 0.5 and not got["both_clean"][0]


def test_chance_is_judged_shift_by_shift():
    """Runs that a shift makes often in one of many shifts must not vanish in the mean."""
    names, n = two.NAMES, 1
    rng = np.random.default_rng(0)
    x = [(0, 0, 0, names.index(p), t) for p in "AMB" for t in rng.choice(60_000, 900, False)]
    raw = {"seeds": np.arange(n), "quiet_ms": np.array(60_000), "onsets": np.array(x)}
    chance = two_recall.per_minute(raw)["chance"][0, 0, 0, 0]
    assert chance.shape == (two_recall.SHIFTS,) and chance.std() > 0 and chance.min() > 6
