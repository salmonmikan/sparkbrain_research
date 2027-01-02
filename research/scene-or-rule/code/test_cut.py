"""Hand-run checks: python -m pytest research/scene-or-rule/code/test_cut.py"""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import outgrow  # noqa: E402
from clue import now  # noqa: E402
from outgrow import WAYS  # noqa: E402
from still import Still  # noqa: E402
from test_change import World  # noqa: E402

SEED = 5
TINY = outgrow.Away(8, 4, 2, 2, ("firm11",), 6, 6, odd=0.1)
MORE = {"cut", "other", "kept", "stood"}


def test_the_life_is_the_same_to_the_bit() -> None:
    outgrow.PLANS |= {"tiny": TINY, "tinycut": replace(TINY, cut=True)}
    try:
        a, b = (outgrow.job((SEED, "kin11", part)) for part in ("tiny", "tinycut"))
        q = outgrow.quantities(b)
    finally:
        del outgrow.PLANS["tiny"], outgrow.PLANS["tinycut"]
    cut = [r for r in b["reads"] if MORE <= set(r)]
    assert [r["v"] for r in cut] == [22, 24] and all("third" in r for r in cut)
    assert all(b["where"][r["v"]] == b["gone_scene"] for r in cut)
    b["reads"] = [{k: x for k, x in r.items() if k not in MORE} for r in b["reads"]]
    assert {k for k in a if a[k] != b[k]} == {"part"}
    assert {"return", "return_cut", "return_other", "return1", "return1_cut"} <= set(q)


def grown() -> tuple[Any, World]:
    life = Still(SEED, WAYS["kin11"], 900_000, SEED)
    w = World(life)
    for s in w.rng.integers(0, 3, 60).tolist():
        w.visit(s)
    return life, w


def test_only_the_sparks_named_say_nothing_and_only_if_they_still_live() -> None:
    life, w = grown()
    cues, sparks = [p[0] for p in w.pairs[:3]], list(life.at.values())
    before, state = now(life, cues, 7), life.g.state()
    assert outgrow.muted(life, cues, 7, []) == before
    less = outgrow.muted(life, cues, 7, sparks)
    assert np.sum(less) < np.sum(before)
    assert all(np.array_equal(x, life.g.state()[k]) for k, x in state.items())
    life.at = {}  # others stand in these places now
    assert outgrow.muted(life, cues, 7, sparks) == before


def test_the_sparks_of_a_seat_are_those_that_hear_its_ring() -> None:
    life, _ = grown()
    which = {w[1:]: u for u, w in life.witness.items()}
    found = 0
    for ring, e in life.ear_of.items():
        if e in life.free:
            continue
        pairs = [life.witness[u][1:] for u, w in life.says.items() if w[e] > 0]
        cues, rests = [p[0] for p in pairs], [[p[1]] for p in pairs]
        got = outgrow.of_seat(life, cues, rests, [0] * len(pairs))
        assert {s.unit for s in got} == {u for u, s in life.at.items() if ring in s.source}
        found += len(got)
    assert found and which
    assert not outgrow.of_seat(life, [(0, 1)], [[(2, 3)]], [0])


def test_the_lines_can_be_read_from_rows(tmp_path: Path) -> None:
    import gzip
    import json

    import judge12

    outgrow.PLANS["tiny"] = replace(TINY, cut=True)
    try:
        rows = [outgrow.job((SEED, arm, "tiny")) for arm in judge12.ARMS]
        with gzip.open(tmp_path / "raw.jsonl.gz", "wt") as f:
            f.writelines(json.dumps(r) + "\n" for r in rows)
        n = judge12.count(judge12.table(tmp_path, judge12.ARMS))
        q = outgrow.quantities(rows[1])
    finally:
        del outgrow.PLANS["tiny"]
    assert n["kin11_return1_whole-cut"][0] == q["return1"] - q["return1_cut"]
    n |= {k: [0.0, 0.0, 0.0] for k in ("old_left_20_kin11-firm11", "then_kin11-firm11")}
    assert set(judge12.MAIN) < {k[:2] for k in judge12.lines(n)}
