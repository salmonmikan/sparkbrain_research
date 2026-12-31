"""ever.py and judge5.py: a continuation never comes back, and what is counted as old."""

from __future__ import annotations

import again
import ever
import judge5
import numpy as np
import pytest
import wobble
from day import World


def test_a_continuation_never_comes_back() -> None:
    for seed in range(3):
        rs, s = ever.lasting(World(seed), np.random.default_rng([seed, 4]))
        assert len(rs) == ever.HOURS + ever.NEVER == 32
        for i in range(3):
            assert len({r[i][0] for r in rs}) == 1
            rests = [r[i][1] for r in rs]
            assert len(set(rests)) == 32
            for h, rest in enumerate(rests):
                assert all(len(set(rest) & set(o)) <= 1 for o in rests[max(h - 3, 0) : h])
        assert not {a for a, _ in s} & {a for a, _ in rs[0]}


def test_what_is_old() -> None:
    # recall 1 now, 0.5 of the last three, 0.3 of those before, 0.1 of what never came
    rs = [[v, v] for v in [0.3] * 7 + [0.5] * 3 + [1.0] + [0.1] * 21]
    row = {"sparks": 9, "held": 3, "now": 10}
    row |= {at: [*rs, [0.6, 0.7], [0.4, 0.45]] for at in judge5.LOOKS}
    got = judge5.numbers(row)
    assert got["ten_first"] == pytest.approx(0.5)
    assert got["gone_recent_whole"] == pytest.approx(0.4)
    assert got["gone_last_whole"] == pytest.approx(0.4)
    assert got["gone_old_whole"] == pytest.approx(0.2)
    assert (got["gone_S_whole"], got["after_N_whole"]) == (0.7, 0.45)
    assert "gone_old_whole" in judge5.numbers(row | {"now": 23})
    assert "gone_old_whole" not in judge5.numbers(row | {"now": 7})


def test_who_still_lives() -> None:
    rs = [[((2, 1, 0), (8 + (h + i) % 6, 14, 15)) for i in range(3)] for h in range(12)]
    ears = [[sorted(c), sorted(n), 0] for h in (9, 10, 11) for c, n in rs[h][:2]]
    got = judge5.alive({"now": 11, "ears": ears[4:]}, rs)
    assert got["alive_now"] == pytest.approx(2 / 3)


def test_a_day_has_its_own_file() -> None:
    # those of experiment 4 keep the name they have
    assert wobble.named("refill", "swap", "more", 1.0, 41) == "refill_more100_41.json.gz"
    names = {wobble.named("refill", day, "more", 1.0, 41) for day in again.DAYS}
    assert len(names) == len(again.DAYS)
