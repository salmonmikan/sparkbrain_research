"""The times are parted by which middles came on."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import where


def test_every_time_falls_in_one_case():
    got = np.zeros((1, len(where.POKES), 5, len(where.WHAT)), bool)
    #            own, other, M, B, D
    got[0, 0] = [
        [1, 0, 1, 1, 0],
        [0, 1, 1, 0, 1],
        [1, 1, 1, 1, 1],
        [0, 0, 1, 0, 0],
        [1, 0, 0, 1, 0],
    ]
    got[0, 1:] = True  # other pokes do not count here
    x = where.parted(got)
    assert x["all"] == [1.0, 0.6, 0.4]
    assert x["M"] == [0.8, 0.5, 0.5]
    assert x["M_right"] == [0.2, 1.0, 0.0]
    assert x["M_wrong"] == [0.2, 0.0, 1.0]
    assert x["M_both"] == [0.2, 1.0, 1.0]
    assert x["M_neither"] == [0.2, 0.0, 0.0]
    assert x["no_M"] == [0.2, 1.0, 0.0]
