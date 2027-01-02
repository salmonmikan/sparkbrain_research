"""The counts in look.py that the notes of small try 7 rest on."""

import look
import numpy as np


def test_halves_cut_the_fewest_and_reach_follows_chains() -> None:
    grew = np.zeros((8, 8))
    one, two = (0, 2, 5, 7), (1, 3, 4, 6)
    for way in (one, two):
        for a, b in zip(way, way[1:], strict=False):
            grew[a, b] = grew[b, a] = 1
    other = np.isin(np.arange(8), one)[:, None] != np.isin(np.arange(8), one)
    assert (look.halves(grew) == other).all()
    assert (~look.reach(grew > 0) == other).all()
