"""Hand-run checks: python -m pytest research/rule-reversal/code/test_exp11.py"""

from __future__ import annotations

import sys
from dataclasses import replace
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402
from exp3 import live  # noqa: E402
from exp10 import ARMS as BEFORE  # noqa: E402
from exp10 import CALM  # noqa: E402
from exp11 import ARMS, BASE, TRIES, Kept, bare, leads, quantities  # noqa: E402
from hush import Hush  # noqa: E402
from turn import CURRENT  # noqa: E402
from voice import Voice  # noqa: E402

SEED = 7
SMALL = replace(CALM, visits=40, turns=16, gone=8, after=(0, 1))


def test_without_hush_nothing_changes() -> None:
    old = live(SEED, "plain", SMALL, SEED, BEFORE, Voice)
    new = live(SEED, "plain", SMALL, SEED, ARMS, Hush)
    assert old == new


@lru_cache
def grown(arm: str) -> Hush:
    live(SEED, arm, SMALL, SEED, ARMS, Kept)
    return Kept.last  # type: ignore[return-value]


def test_what_is_quieted_is_never_the_cue_nor_the_rest() -> None:
    life = grown("hush")
    assert life.quiets
    for unit, shares in life.quiets.items():
        spark = life.at[unit]
        assert not set(shares) & {*map(int, spark.source), *map(int, spark.target)}
        assert all(0 < x <= 1 for x in shares.values())


def test_by_lot_quiets_other_places_and_never_its_own() -> None:
    life = grown("lot")
    moved = 0
    for unit, shares in life.quiets.items():
        spark, swap = life.at[unit], life.swap[unit]
        to = [swap[u] for u in shares]
        assert len(set(to)) == len(shares)  # as many
        assert not set(to) & {*map(int, spark.source), *map(int, spark.target)}
        moved += sum(a != b for a, b in swap.items())
    assert moved


def test_a_link_that_quiets_quiets() -> None:
    """The same field and the same noise, with the unit's links on and off: after its cue the
    places it quiets most fire less."""
    life = grown("hush")
    off = on = 0
    for unit, shares in life.quiets.items():
        spark = life.at[unit]
        cue = [list(map(int, life.g.receptors)).index(int(u)) for u in spark.source]
        most = [u for u, x in shares.items() if x >= 0.5]
        for k in range(20):
            for told in (False, True):
                g = life.g.frozen(k, 100)
                life.tell_places(g, spark, told)
                g.run(20)
                g.inject([(0, r, CURRENT) for r in cue])
                g.run(5)
                _, u, _ = g.run(18)
                n = int(np.isin(u, most).sum())
                on, off = on + n * told, off + n * (not told)
    assert on < 0.8 * off


def test_bare_has_no_born_unit_firing_and_leads_have_the_right_shape() -> None:
    row = live(SEED, "plain", SMALL, SEED, ARMS, Kept)
    life = Kept.last
    out = bare(life, [p[0] for p in row["pairs"][:3]], SEED)
    assert out.shape == (3, 16, 2) and out.max() <= 2 * TRIES * 9
    lead = leads({**row, "bare": out.tolist()})
    assert lead.shape == (3, 3) and np.isfinite(lead).all()
    q = quantities({**row, "tests": (row["tests"] * 5)[:5], "quiet": []})
    assert 0 <= q["stuck"] <= 1 and q["quiet"] == 0 and BASE.hush == 0
