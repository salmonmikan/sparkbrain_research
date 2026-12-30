"""The cued fields are those of experiment 2, the pokes land where they should, and the answers
are read from the right places."""

import cue
import numpy as np
import two_recall
from recall import order
from two_recall import two

TOP, AT = 320, {"A": 2, "M": 19, "B": 39, "C": 33, "N": 25, "D": 8}


def stand_ins():
    """For each place the units that fire within 15 ms of its poke much more often than without
    it, before learning."""
    f = order.Field(two_recall.PHYSICS, 5, 9000, TOP)
    more = np.zeros((len(AT), f.n))
    for _ in range(15):
        f.run(500)
        for j, at in enumerate(AT.values()):
            for sign in (1, -1):
                b = f.branch()
                if sign > 0:
                    b.inject(order.poke(range(at, at + two.SIZE)))
                more[j, np.unique(b.run(15)[1])] += sign / 15
    return np.where(more.max(0) >= 0.4, more.argmax(0), -1)


OWNER = stand_ins()


def test_fields_of_experiment_2_with_pokes():
    args = (3, "X", TOP, OWNER, range(6), AT, 2000)
    free, cued, about, link = cue.life(args)
    rows, rates = two_recall.life(args)
    # experiment 2 drew the noise of the lesson for a longer life, so only the rate is alike
    assert link.shape == (6, 6) and abs(about[0] - rates[0, 0]) < 2 and len(free) and len(rows)

    def comes_on(c, place, at):
        x = cued[(cued[:, 0] == c) & (cued[:, 2] == list(AT).index(place))]
        return len(set(x[(x[:, 3] >= at) & (x[:, 3] < at + 20), 1])) / cue.TRIALS

    # each start and each middle, poked alone, comes on far more often than with no poke
    for c, poked in enumerate(cue.CUES):
        if len(poked) == 1:
            assert comes_on(c, poked[0], 0) >= comes_on(0, poked[0], 0) + 0.3, poked
    assert max(comes_on(c, p, 40) - comes_on(0, p, 40) for c, p in ((3, "M"), (4, "N"))) >= 0.3


def test_answers_are_read_from_the_right_places():
    names, a = two.NAMES, {p: i for i, p in enumerate(two.NAMES)}
    cued = [(0, 0, 1, 12, a["A"], 5), (0, 0, 1, 13, a["M"], 5), (0, 0, 2, 0, a["C"], 5)]
    for k in range(12):  # X: poking A runs to B; poking C and N ends at B, the other end
        cued += [(0, 0, 1, k, a[p], 5 + 20 * i) for i, p in enumerate("AMB")]
        cued += [(0, 0, 4, k, a[p], 5 + 38 * i) for i, p in enumerate("CNB")]
        cued += [(1, 0, 1, k, a[p], 5 + 20 * i) for i, p in enumerate("AMB")]  # Y: a mixed one
        cued += [(0, 0, 5, k, a[p], 5 + 50 * i) for i, p in enumerate("MB")]
    free = [(0, 0, a[p], 1000 * k + 20 * i) for k in range(8) for i, p in enumerate("CND")]
    raw = {
        "seeds": np.arange(1), "quiet_ms": np.array(60_000), "free": np.array(free),
        "cued": np.array(cued), "link": np.arange(5 * 36).reshape(5, 1, 6, 6),
    }  # fmt: skip
    got = {k: v[:, 0, 0] for k, v in cue.answers(raw).items()}  # (pairing, order) when taught
    nan = np.nan  # the cue did not work often enough
    same = np.testing.assert_allclose  # nan equals nan
    same(got["start_on"], [[13 / cue.TRIALS, 1 / cue.TRIALS], [12 / cue.TRIALS, 0]])
    same(got["to_middle"], [[12 / 13, nan], [1, nan]])
    same(got["to_own"], [[12 / 13, nan], [0, nan]])
    same(got["to_other"], [[0, nan], [1, nan]])
    same(got["end_own"], [[nan, 0], [nan, nan]])
    same(got["end_other"], [[nan, 1], [nan, nan]])
    same(got["alone_on"], [[12 / cue.TRIALS, 0], [0, 0]])
    same(got["mid_own"], [[1, nan], [nan, nan]])
    same(got["mid_other"], [[0, nan], [nan, nan]])
    assert got["own"].tolist() == [[0, 8], [0, 0]]
    m, b, d = (names.index(p) for p in "MBD")
    assert got["link_2"][0, 0] == 6 * m + b and got["link_other"][0, 0] == 6 * m + d


def test_the_answer_of_the_plan():
    def row(whole, first, second):
        got = {"whole": whole, "first": first, "second": second}
        out = {"topology": 1, "usable": True, "runaway": 0, "burst": 0}
        for k in cue.KINDS:
            out[f"own_silent_{k}"] = 0.0
            for c, (own, other) in cue.CUED.items():
                out[f"{own}_silent_{k}"] = got[c] if k == "taught" else 0.0
                out[f"{other}_silent_{k}"] = 0.0
                out[f"answers_{c}_silent_{k}"] = float(k == "taught" and got[c] >= cue.ANSWERS)
        return out

    def answer(*means):
        jitter = np.random.default_rng(0).normal(0, 0.01, (24, 3))
        return cue.over_wirings([row(*(np.array(means) + x)) for x in jitter])["answer"]

    assert answer(0.8, 0.9, 0.9) == "asleep"
    assert answer(0.02, 0.4, 0.0) == answer(0.02, 0.0, 0.4) == "part"
    assert answer(0.0, 0.0, 0.0) == "gone"
