"""Hand-run checks: python -m pytest research/similar-stimuli/code/test_exp10.py"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path[:0] = [str(Path(__file__).resolve().parent)]

import exp10  # noqa: E402

# isort: split
import numpy as np  # noqa: E402
import pytest  # noqa: E402
from exp1 import TRIES  # noqa: E402
from exp5 import FIRST, KINDS  # noqa: E402
from near import clean, different, on_or_next  # noqa: E402


def test_each_level_is_as_close_as_it_says() -> None:
    for seed in range(100):
        for n, level in enumerate(exp10.LEVELS):
            cues, rests = exp10.world(level, np.random.default_rng([seed, 101, n]))
            assert len(set(cues)) == len(rests) == FIRST
            assert all(on_or_next(r, c) == 0 for r, c in zip(rests, cues, strict=True))
            common = set(cues[0]).intersection(*cues)
            assert len(common) == {"one": 1, "all": 2}.get(level, len(common))
            for i in range(FIRST):
                for j in range(i):
                    x, y = cues[i], cues[j]
                    if level == "all" or (level == "pairs" and i // 2 == j // 2):
                        assert exp10.twins(x, y)
                        assert exp10.nearest(cues, i) != [] and j in exp10.nearest(cues, i)
                    elif level == "one":
                        assert len(set(x) & set(y)) == 1
                    else:
                        assert different(x, y)


def test_reader_knows_what_cannot_be_told() -> None:
    cues = [(1, 6, 11), (1, 6, 14), (3, 8, 12), (0, 5, 9)]
    asks = [(0, clean((1, 6, 11))), (0, clean((1, 6))), (2, clean((3, 8)))]
    sure = exp10.reader(cues, asks)
    assert sure[0] == sure[2] == 1.0
    assert sure[1] == pytest.approx(0.5, abs=0.12)


def test_arms_differ_only_in_narrowing(monkeypatch: Any) -> None:
    monkeypatch.setattr(exp10, "SLOTS", 160)
    monkeypatch.setattr(exp10, "AT", (12, 40))
    monkeypatch.setattr(exp10, "LATE", (40,))
    rows = {a: exp10.job((3, a, 900, "all")) for a in exp10.ARMS}
    cap, still = rows["cap"], rows["open"]
    assert cap["cues"] == still["cues"] and cap["sure"] == still["sure"]
    assert {x for k in still["kept"] for x in k[1:3] if x is not None} == {1.0}
    assert {x for k in cap["kept"] for x in k[1:3] if x is not None} != {1.0}
    assert exp10.measure(still)["leans_alone"] == 0.5


def test_measure_counts_by_hand() -> None:
    cues = [(1, 6, 11), (1, 6, 14), (3, 8, 12), (3, 8, 15)]
    hits = {0: [TRIES, TRIES // 2, 0, 0], 1: [0, TRIES, 0, 0]}
    hits |= {2: [0, 0, TRIES, 0], 3: [0, 0, 0, TRIES]}
    row = {
        "level": "pairs", "cues": cues, "sure": [1.0] * (FIRST * len(KINDS)),
        "asked": [[a, i, k, hits[i]] for a in exp10.AT for i in range(FIRST) for k in KINDS],
        "kept": [[0, 0.5, 1.5, 3, 1], [1, 0.0, 0.0, 0, 2], [1, 0.9, None, 1, 0]],
        "alive": [2], "births": [], "hz": [1, 2], "verdicts": [3, 3],
    }  # fmt: skip
    q = exp10.measure(row)
    assert q["clean_right_late"] == 1.0
    assert q["clean_near_late"] == pytest.approx(0.125)
    assert q["clean_wrong_late"] == pytest.approx(0.125 / 3)
    assert q["clean_gap_late"] == pytest.approx(0.875)
    assert q["leans_alone"] == pytest.approx((0.75 + 0.5) / 2)
