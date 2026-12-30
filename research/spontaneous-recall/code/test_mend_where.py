import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import mend_where  # noqa: E402


def test_every_order_has_one_of_each_kind():
    for a in range(4):
        assert sorted(mend_where.kind(a, b) for b in range(4)) == sorted(mend_where.KINDS)


def test_an_order_that_always_comes_up_comes_up_again():
    up = np.zeros((4, 8), bool)
    up[0] = True
    got = mend_where.counts(up)
    assert got["same_order"].tolist() == [56, 56]
    assert got["same_life"].tolist() == [8, 0]
    assert sum(got[k][1] for k in mend_where.KINDS[1:]) == 0
    assert mend_where.extremes(up) == [0.25, 0.75]
