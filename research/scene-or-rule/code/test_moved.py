"""Hand-run checks: python -m pytest research/scene-or-rule/code/test_moved.py"""

from __future__ import annotations

import gzip
import json
import sys
from dataclasses import replace
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import judge13  # noqa: E402
import outgrow  # noqa: E402
from often import world  # noqa: E402

TINY = outgrow.Away(8, 4, 2, 2, ("firm11",), 6, 12, odd=0.1)


def test_one_rule_of_the_scene_away_changes_and_no_two_scenes_grow_alike() -> None:
    plan = outgrow.PLANS["moved13"]
    for seed in range(15680, 15760):
        old = world(seed, plan)[1][-1]
        for s in range(4):
            new = outgrow.moved(seed, old, s)
            assert [new[k] for k in range(4) if k != s] == [old[k] for k in range(4) if k != s]
            assert sum(a != b for a, b in zip(new[s], old[s], strict=True)) == 1
            assert new == outgrow.moved(seed, old, s)


def test_the_life_is_the_same_until_the_scene_comes_back() -> None:
    outgrow.PLANS |= {"tiny": TINY, "tinymoved": replace(TINY, moved=True)}
    try:
        a, b = (outgrow.job((5, "kin11", part)) for part in ("tiny", "tinymoved"))
        q, p = outgrow.quantities(b), outgrow.quantities(a)
    finally:
        del outgrow.PLANS["tiny"], outgrow.PLANS["tinymoved"]
    start = 8 + 2 * 4 + 6
    assert b["lives"][:-1] == a["lives"] and b["lives"][-1] != a["lives"][-1]
    assert a["where"] == b["where"] and a["asked"] == b["asked"] and a["held"] == b["held"]
    assert a["stood"][:start] == b["stood"][:start] and a["alive"][:start] == b["alive"][:start]
    early = [[r for r in x["reads"] if r["v"] < start] for x in (a, b)]
    assert early[0] == early[1] and a["reads"] != b["reads"]
    assert {"swap_soon", "swap_soon_was", "swap_soon_same", "swap_seat", "swap_many"} <= set(q)
    assert not {k for k in p if k.startswith("swap")}
    assert all(p[k] == q[k] for k in ("away_told", "away_lives", "away_seat", "all", "alive_0"))


def test_the_judge_counts_every_line(tmp_path: Path) -> None:
    outgrow.PLANS["tiny"] = replace(TINY, moved=True)
    try:
        rows = [outgrow.job((5, arm, "tiny")) for arm in judge13.ARMS]
        with gzip.open(tmp_path / "raw.jsonl.gz", "wt") as f:
            f.writelines(json.dumps(r) + "\n" for r in rows)
        n = judge13.count(judge13.table(tmp_path, judge13.ARMS))
        q = outgrow.quantities(rows[1])
    finally:
        del outgrow.PLANS["tiny"]
    assert n["kin11_swap_soon_new-was"][0] == q["swap_soon"] - q["swap_soon_was"]
    for k in ("swap_then_kin11-firm11", "swap_then_was_kin11-firm11", "kin11_swap_then_new-was"):
        n.setdefault(k, [0.0, 0.0, 0.0])  # the tiny life ends before the fifth visit
    assert set(judge13.MAIN) < {k[:2] for k in judge13.lines(n)}
