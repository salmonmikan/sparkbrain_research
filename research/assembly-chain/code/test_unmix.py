"""The four rules differ only in what misses take, and links are sorted by the taught places."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import two
import unmix

PLACES = {p: range(s, s + 4) for p, s in zip("AMBCND", (0, 8, 16, 24, 32, 40), strict=True)}


def test_sort_links():
    taught = two.orders("separate", "X")
    row = two.WIDTH  # one row down, same column
    new = np.array(
        [
            [0, 8 + row, 0.4, 1],  # A -> M
            [1, 16, 0.6, 1],  # A -> B
            [8, 0, 0.9, 1],  # M -> A: backward
            [0, 32, 0.2, 1],  # A -> N
            [5, 16, 0.1, 1],  # from between the places
        ]
    )
    own, cross, rest = unmix.sort_links(new, taught, PLACES)
    assert own[0] == 2 and np.isclose(own[1], 0.5)
    assert cross == (1, 0.2) and rest[0] == 2 and np.isclose(rest[1], 0.5)
    assert unmix.sort_links(new[:0], taught, PLACES) == [(0, 0.0)] * 3


def test_verdict_needs_less_of_the_other_end_and_not_less_of_the_own():
    def row(i, own, other):
        r = {}
        for k in unmix.MISS:
            o, x = (own, other) if k == "miss" else (0.4, 0.3)
            got = {m: [0.1, 0.0, 0.2] for m in two.MEASURES}
            got |= {"own": [o + i / 1000], "other": [x - i / 1000], "lead": [o - x + i / 500]}
            r |= {f"{m}_separate_{k}": v for m, v in got.items()}
            r |= {f"passes_separate_{k}": k == "miss", f"runaway_separate_{k}": 0}
            r |= {f"new_separate_{k}": 9, f"taken_{k}": 1}
            r |= {f"{a}_{b}_{k}": 1.0 for a in ("links", "weight") for b in unmix.LINKS}
        return r

    def verdict(own, other):
        return unmix.over_wirings([row(i, own, other) for i in range(24)])["verdict"]

    good, dull = verdict(0.39, 0.2), verdict(0.25, 0.15)
    assert good["less_mixing"] and good["rule"]["more"] and good["which"]["more"]
    assert good["general_miss"] and not good["general_none"]
    assert not dull["less_mixing"] and dull["rule"]["level"] and not dull["rule"]["more"]
