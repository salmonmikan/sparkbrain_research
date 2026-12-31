"""Orders are drawn as said, and the lead is not moved by a field that lights up everywhere."""

import sys
from multiprocessing.pool import ThreadPool
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import full


def test_orders():
    at = [0, 6, 14, 23, 31, 40]
    for seed in range(20):
        last, before = full.orders(seed, 1, at)
        assert len(before) == full.SLOTS and len(set(last) | set(before[0])) == full.PLACES
        assert all(sorted(b) == sorted(before[0]) for b in before)
        assert len({tuple(b) for b in before[:6]}) == 6
        assert max(abs(at[a] - at[b]) for a, b in zip(last, last[1:], strict=False)) <= full.FAR


def test_lead():
    m, o = np.zeros((6, 6)), np.array([4, 0, 2])
    m[4, 0] = m[0, 2] = 0.6
    assert np.isclose(full.lead(m, o), 0.4) and np.isclose(full.lead(m, o[::-1]), -0.4)
    assert np.isclose(full.lead(m + 0.3, o), 0.4)


def test_the_lines():
    def answer(back, opened, closes=(0.3, 0.2, 0.4), full_=0.95):
        got = {"full_once_8": full_, "closes_8": closes, "back_helps_8": back}
        return full.judge(got | {"open_helps_8": opened})["answer"]

    up, flat, wide = (0.2, 0.1, 0.3), (0.0, -0.05, 0.05), (0.05, -0.05, 0.15)
    assert answer(up, flat) == "places are the limit, and giving back helps"
    assert answer(flat, flat) == "places run out, but they are not the limit"
    assert answer(flat, up) == answer(flat, wide) == answer(flat, flat, full_=0.5) == "open"
    assert answer(flat, flat, closes=flat) == "keeps learning"


def test_too_few_wirings_give_no_verdict(monkeypatch):
    nothing = np.zeros((full.PLACES, 1))
    monkeypatch.setattr(full, "Pool", ThreadPool)
    monkeypatch.setattr(full, "hits", lambda job: nothing)
    monkeypatch.setattr(full, "pick", lambda seen, t: (0, [], None))
    with pytest.raises(SystemExit, match="only 0 of the 2"):
        full.collect(range(5), 1, 2, 2)
