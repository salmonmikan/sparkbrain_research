"""Hand-run checks: python -m pytest research/context-in-field/code/test_mended.py"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import mended  # noqa: E402
import unsaid  # noqa: E402
from scene import stimuli  # noqa: E402

SEED = 3


def show(life: unsaid.Found, pair: tuple[tuple[int, ...], tuple[int, ...]]) -> None:
    life.touch(pair[0], "cue")
    life.run(unsaid.GAP - 2)
    life.touch(pair[1], "rest")
    life.run(1111)


def test_a_seat_that_is_contradicted_again_and_again_is_open_again_and_can_be_taken() -> None:
    pairs, _ = stimuli(SEED, 4, True)
    for name in ("give", "mended"):
        life = unsaid.Found(SEED, mended.ARMS[name].shape, 200000, SEED)
        life.run(3000)
        for _ in range(4):
            for p in pairs[:3]:
                show(life, p)
        ((_, ear, on),) = life.taken
        assert {life.witness[u][1:] for u in on} <= {tuple(map(tuple, p)) for p in pairs[:3]}
        assert life.going() and not life.gone
        life.wear[ear] = 0.9  # as if much had spoken against it
        ring = life.going()
        for p in pairs[3:]:  # some pair of another scene, whose cue has another rest here
            show(life, p)
            if life.going() != ring:
                break
        if name == "mended":
            assert not life.gone and ear not in life.free
            continue
        assert [e for _, e in life.gone] == [ear] and ear in life.free
        assert all(w[ear] == 0 for w in life.says.values())
        for _ in range(4):
            for p in pairs[:3]:
                show(life, p)
        assert len(life.taken) == 2 and life.going()


def test_every_arm_can_be_read_and_the_worlds_are_the_same() -> None:
    mended.PLANS["tiny"] = mended.Plan(12, 4, tuple(mended.ARMS), 0.3)
    try:
        rows = {r["arm"]: r for r in mended.job((SEED, tuple(mended.ARMS), "tiny"))}
    finally:
        del mended.PLANS["tiny"]
    assert len({str(r["where"]) for r in rows.values()}) == 1
    assert rows["give_slip"]["odd"] == rows["mended_slip"]["odd"] and "odd" not in rows["give"]
    assert 0 < np.mean(rows["give_slip"]["odd"]) < 0.6
    for arm, row in rows.items():
        q = mended.quantities(row)
        assert ("gone" in q) == (arm != "blind") and q["lost"] in (0.0, 1.0)
        assert arm.startswith("give") or not q.get("gone")
