"""Two orders: what is taught, how the places are chosen, and how a continuation is counted."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import two
from two import grow, order

AT = {"A": 0, "M": 10, "B": 20, "C": 30, "N": 25, "D": 15}
PLACES = {p: range(s, s + two.SIZE) for p, s in AT.items()}


def test_cycles():
    for task in two.TASKS:
        for pair in two.PAIRS:
            both = two.orders(task, pair)
            assert {o[2] for o in both} == {"B", "D"}
            assert (both[0][1] == both[1][1]) == (task == "shared")
            got = two.cycles(task, pair, 5, PLACES)
            assert len(got) == 2 * two.CYCLES
            seen = [tuple(sorted({(t, r // 5 * 5 if r % 5 else r) for t, r, _ in c})) for c in got]
            assert sorted(seen.count(s) for s in set(seen)) == [two.CYCLES] * 2
    # the two pairings differ only in the ends, and the turn of the orders is the same
    x, y = (two.cycles("shared", p, 5, PLACES) for p in two.PAIRS)
    for a, b in zip(x, y, strict=True):
        assert [k for k in a if k[0] < 80] == [k for k in b if k[0] < 80] and a != b


def test_choose():
    n = two.WIDTH - two.SIZE + 1
    share = np.zeros((n + 1, n))
    share[1:] = np.eye(n)  # every place has its own Assembly
    at = two.choose(share, 1)
    assert list(at) == list(two.NAMES)
    assert min(np.diff(sorted(at.values()))) >= two.APART
    assert all(abs(at[a] - at[b]) <= two.FAR for a, b in two.STEPS)
    share[1:] = 1  # all places alike
    assert two.choose(share, 1) == {}


def test_relayed():
    on = np.zeros((5, 3, two.RUN_MS), bool)
    on[:, 0, 5] = True
    on[0, 1, 30] = on[0, 2, 60] = True  # in order, in time
    on[1, 1, 30] = on[1, 2, 20] = True  # the end before the middle
    on[2, 1, 30] = on[2, 2, 75] = True  # the end too late
    on[3, 2, 40] = True  # no middle
    on[4, 1, 30] = on[4, 2, 60] = True
    on[4, 0] = False
    assert two.relayed(on, 0, (1,), 2).tolist() == [True, False, False, False, False]


def test_summary_counts_the_own_end():
    """A made-up field in which A leads to B's place in X and to D's in Y, and C to none."""
    k, lives = 6, 3
    raw = {"owner": np.arange(k), "seeds": np.arange(lives), "at": np.array(list(AT.values()))}
    before = [
        (0, s, p + 1, b, 5, p)
        for s in range(lives)
        for p in range(k)
        for b in range(order.BRANCHES)
    ]
    events = [
        (c, s, 1, b, 50, two.NAMES.index("B" if pair == "X" else "D"))
        for c, (_, pair, _) in enumerate(two.CONDITIONS)
        for s in range(lives)
        for b in range(order.BRANCHES)
    ]
    raw |= {"before_events": np.array(before), "events": np.array(events)}
    raw |= {x: np.zeros((len(two.CONDITIONS), lives)) for x in ("highs", "new")}
    s = two.summarise(raw, 1)
    assert s["usable"] and s["place_assembly"] == dict(zip(two.NAMES, range(k), strict=True))
    for task, kind in two.FIELDS:
        assert s[f"lead_A_{task}_{kind}"][0] == 1 and s[f"lead_C_{task}_{kind}"][0] == 0
        assert s[f"lead_{task}_{kind}"][0] == 0.5 and not s[f"passes_{task}_{kind}"]


def test_wide_field_grows_with_its_own_distances():
    physics = order.FieldPhysics(inhibition=2.0, width=two.WIDTH)
    pairs = np.array([[0, 47], [0, 48]])  # the ends of a row, and one row down
    assert np.allclose(grow.delays(pairs, two.WIDTH), [1 + 1.4 * 47, 2.4])
    grow.install()
    ref, lives = order.Field(physics, 0, 1, 320), []

    def prepare(live):
        grow.use(live, ref.src, ref.dst, ref.w, two.GROWTH["grow"], 3, two.WIDTH)
        lives.append(live)

    order.train(3, 320, two.cycles("shared", "X", 3, PLACES), physics, order.RULE, prepare)
    new = grow.born(lives[0])
    assert len(new) > 100 and new[:, :2].max() >= 128
