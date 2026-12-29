import grown_cut
import numpy as np


def test_what_is_taken_away():
    # columns 0-3 are left, 6-9 middle, 12-15 right (16 units in a row)
    ends = [(0, 6), (17, 25), (6, 12), (6, 0), (12, 6), (0, 12), (5, 6), (0, 1)]
    new = np.array([(s, t, 0.5, 1.0) for s, t in ends])
    on = grown_cut.onward(new, "LMR")
    assert on.tolist() == [True, True, True, False, False, False, False, False]
    assert grown_cut.onward(new, "RML").tolist() == [False, False, False, True, True] + [False] * 3
    rng = np.random.default_rng(1)
    got = {cut: grown_cut.kept(on, cut, rng) for cut in grown_cut.CUTS}
    assert got["all"].all() and not got["none"].any()
    assert (got["no_onward"] == ~on).all() and (got["only_onward"] == on).all()
    assert got["no_other"][on].all() and (~got["no_other"]).sum() == on.sum()
