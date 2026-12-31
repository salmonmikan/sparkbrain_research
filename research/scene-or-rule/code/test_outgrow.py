"""Hand-run checks: python -m pytest research/scene-or-rule/code/test_outgrow.py"""

from __future__ import annotations

import sys
from dataclasses import fields
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import often  # noqa: E402
import outgrow  # noqa: E402
from keep import Keeping, Kept  # noqa: E402
from shed import Shed, Shedding  # noqa: E402
from test_change import World  # noqa: E402

SEED = 5


def test_no_setting_of_the_old_forms_is_touched() -> None:
    mine, old = Shedding(), Keeping()
    assert all(getattr(mine, f.name) == getattr(old, f.name) for f in fields(Keeping))


def test_without_rows_it_is_the_field_of_experiment_2() -> None:
    plan, got = often.Plan(30, 10, 2, 2, ("keep",)), []
    was = often.Kept, often.WAYS["keep"]
    try:
        for often.Kept, often.WAYS["keep"] in ((Kept, Keeping()), (Shed, Shedding(row=0))):
            got.append(often.live(SEED, "keep", plan))
    finally:
        often.Kept, often.WAYS["keep"] = was
    assert got[0] == got[1]


def grown(shape: Shedding) -> World:
    w = World(Shed(SEED, shape, 2_000_000, SEED))
    for s in w.rng.integers(0, 4, 200).tolist():
        w.visit(s)
        if all(any(w.has(e) == w.three(k) for e in w.life.ears) for k in range(4)):
            for _ in range(5):
                for s in range(4):
                    w.visit(s)
            return w
    raise AssertionError("not every scene got a seat")


def uses(life: Shed) -> dict[int, float]:
    s = life.g.state()
    return {u: float(s["use"][s["src"] == u].max(initial=0.0)) for u in life.at}


def test_silence_costs_nothing_and_being_wrong_does() -> None:
    w = grown(Shedding(row=2))
    life = w.life
    before, n = uses(life), len(life.lost)
    life.run(20_000)  # nothing comes: nobody speaks on a cue, nobody is wrong
    assert len(life.lost) == n
    assert all(before[u] == x for u, x in uses(life).items())
    spark = max((s for s in life.at.values() if set(s.source) & set(life.rings)),
                key=lambda s: before[s.unit])  # fmt: skip
    life.wrong[spark.unit] = 1
    spark.fired.append(life.g.t - float(spark.delay[0]))  # as if it had just spoken ...
    others = np.setdiff1d(np.arange(16), np.nonzero(np.isin(life.row, spark.target))[0])
    life.touch(tuple(others[:3].tolist()), "something else")  # ... and something else came
    assert uses(life)[spark.unit] == before[spark.unit] / 2
    assert life.lost[-1][1] == spark.t


def test_the_control_goes_no_further_than_most() -> None:
    life = grown(Shedding(row=0, most=3.0)).life
    assert max(uses(life).values()) == 3.0


def test_every_arm_can_be_read() -> None:
    arms = outgrow.PLANS["away"].arms
    outgrow.PLANS["tiny"] = outgrow.Away(8, 4, 8, 2, arms, 5, 6)
    try:
        for arm in arms:
            row = outgrow.job((SEED, arm, "tiny"))
            q = outgrow.quantities(row)
            start = 8 + 4 * 8 + 5
            assert len(row["seats"]) == 11 and len(row["alive"]) == len(row["where"]) == start + 6
            assert row["gone_scene"] not in row["where"][start - 5 : start]
            assert row["where"][start : start + 4].count(row["gone_scene"]) == 2
            assert {
                "grew",
                "many",
                "first",
                "away_first",
                "stay_first",
                "away_third",
                "away_held",
            } <= set(q)
    finally:
        del outgrow.PLANS["tiny"]
