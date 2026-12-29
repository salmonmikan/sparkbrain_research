"""Checks of two_cut.py that need no field."""

from __future__ import annotations

import numpy as np
import two_cut

PLACES = {p: range(s, s + 4) for p, s in zip("AMBCND", (0, 8, 16, 24, 32, 40), strict=True)}
BOTH = (("A", "M", "B"), ("C", "M", "D"))


def column(x: int, y: int) -> tuple[int, int, int]:
    return x + two_cut.two.WIDTH, y, 1


def test_each_cut_takes_the_links_it_names() -> None:
    # A to B, C to D, M to B, A to M, A to D, and one between no taught places
    new = np.array(
        [column(1, 17), column(25, 41), column(9, 18), column(2, 9), column(3, 42), column(5, 6)]
    )
    rng = np.random.default_rng(0)
    took = {c: set(np.flatnonzero(~two_cut.kept(new, c, BOTH, PLACES, rng))) for c in two_cut.CUTS}
    assert took["all"] == set()
    assert took["no_short"] == {0, 1}
    assert took["no_middle"] == {2}
    assert took["only_taught"] == {4, 5}
    assert took["none"] == set(range(6))
    assert len(took["no_other"]) == 2 and not took["no_other"] & {0, 1}
