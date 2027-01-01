"""Hand-run checks: python -m pytest research/scene-or-rule/code/test_back.py"""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import outgrow  # noqa: E402

SEED = 5
TINY = outgrow.Away(8, 4, 2, 2, ("firm",), 6, 24, odd=0.1)
TURN = TINY.first + TINY.times * TINY.then


@pytest.fixture(scope="module")
def rows() -> dict[str, Any]:
    outgrow.PLANS |= {"tiny": TINY, "never": replace(TINY, unmet=True)}
    yield {p: outgrow.job((SEED, "firm", p)) for p in ("tiny", "never")}
    del outgrow.PLANS["tiny"], outgrow.PLANS["never"]


def test_the_unmet_scene_first_comes_at_the_return(rows: dict[str, Any]) -> None:
    met, never = rows["tiny"], rows["never"]
    s = never["gone_scene"]
    assert s == met["gone_scene"]
    assert s in met["where"][:TURN] and s not in never["where"][: TURN + TINY.away]
    assert never["where"][TURN:] == met["where"][TURN:]  # the same life from there on
    same = [v for v in range(TURN) if met["where"][v] != s]
    assert all(met["where"][v] == never["where"][v] for v in same)
    assert all(met[k] == never[k] for k in ("rests", "lives", "changes", "order"))


def test_regained_reads_the_first_visits_of_that_scene(rows: dict[str, Any]) -> None:
    row = rows["tiny"]
    start, s = TURN + TINY.away, row["gone_scene"]
    mine = [v for v in range(start, start + TINY.back) if row["where"][v] == s][:5]
    assert len(mine) == 5
    for knew, wait in (((0, 0, 1, 0, 1), 2), ((0,) * 5, 5), ((1,) * 5, 0)):
        made = row | {"knew": list(row["knew"])}
        for v, k in zip(mine, knew, strict=True):
            made["knew"][v] = k
        q = outgrow.regained(made)
        assert q["regain_wait"] == wait and q["regain_knows"] == pytest.approx(sum(knew) / 5)
    hits = {r["v"]: r["hits"] for r in row["reads"] if "third" not in r}
    first = [sum(outgrow.won(row, hits[v], s, TINY.times)) / 3 for v in mine]
    assert outgrow.regained(row)["regain_first"] == pytest.approx(sum(first) / 5)


def test_the_three_conditions_differ_only_in_what_came_before() -> None:
    short, long, unmet = (outgrow.PLANS[p] for p in ("short9", "long9", "unmet9"))
    assert replace(short, away=long.away) == long and replace(long, unmet=True) == unmet


def test_a_change_need_not_be_met_where_the_scene_never_comes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    got = {"soon": 0.1, "then_new": 0.2, "late": 0.3, "knows": 0.4, "kept": 0.5, "away_lost": 0.6}
    monkeypatch.setattr(outgrow, "quantities", lambda row: got)
    assert set(outgrow.whole({"part": "unmet9"})) == {"knows"}
    assert set(outgrow.whole({"part": "long9"})) == set(got) - {"then_new", "kept", "away_lost"}
    assert set(outgrow.whole({"part": "tenth8"})) == set(got) - {"then_new"}
