"""Hand-run checks: python -m pytest research/scene-or-rule/code/test_often.py"""

from __future__ import annotations

import sys
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import often  # noqa: E402
from keep import Keeping, Kept  # noqa: E402
from test_change import World, grown  # noqa: E402

SEED = 5


def kept(shape: Keeping | None = None) -> World:
    """The world of experiment 1, in the field of experiment 2, with a seat for every scene."""
    w = World(Kept(SEED, shape or Keeping(), 2_000_000, SEED))
    for s in w.rng.integers(0, 4, 200).tolist():
        w.visit(s)
        if all(any(w.has(e) == w.three(k) for e in w.life.ears) for k in range(4)):
            return w
    raise AssertionError("not every scene got a seat")


def test_worlds() -> None:
    plan = often.PLANS["often"]
    for seed in range(8):
        rests, lives, changes = often.world(seed, plan)
        assert len(lives) == plan.times + 1 == len(changes) + 1
        assert all(len({tuple(r) for r in x}) == 3 for x in rests)
        for old, new, (s, i) in zip(lives, lives[1:], changes, strict=False):
            moved = [(k, j) for k in range(4) for j in range(3) if old[k][j] != new[k][j]]
            assert moved == [(s, i)]
            assert all(sum(a == b for a, b in zip(x, y, strict=True)) < 2
                       for x, y in combinations(new, 2))  # fmt: skip
        calm = often.world(seed, plan, calm=True)
        assert calm[0] == rests and calm[2] == changes and all(x == lives[0] for x in calm[1])


def test_steps_between_scenes_do_not_make_a_seat_firm() -> None:
    before = grown().life  # experiment 1's
    life = kept().life
    assert sum(before.firm.values()) > 0 == sum(life.firm.values()) == len(life.strained)


def test_the_seat_follows_and_the_others_stay() -> None:
    w = kept()
    life = w.life
    ear = next(e for e in life.ears if w.has(e) == w.three(0))
    rest = {e: w.has(e) for e in life.ears if e != ear and e not in life.free}
    for _ in range(12):
        w.visit(4)
        if life.bent:
            break
    assert w.has(ear) == w.three(4) and len(life.bent) == 1
    assert {e: w.has(e) for e in rest} == rest


def test_of_two_seats_alike_the_later_goes() -> None:
    w = kept(Keeping(one=False))
    life = w.life
    old = next(e for e in life.ears if w.has(e) == w.three(0))
    new = life.free[0]
    life.free.remove(new)
    life.taken.append((life.g.t, new, []))
    for v in life.says.values():
        v[new] = v[old]
    life.run(10)
    assert life.twins == []
    life.shape = Keeping()
    life.run(10)
    assert [(a, b) for _, a, b in life.twins] == [(new, old)]
    assert new in life.free and w.has(old) == w.three(0)


def test_every_arm_can_be_read() -> None:
    arms = often.PLANS["often"].arms
    often.PLANS["tiny"] = often.Plan(8, 4, 2, 4, arms)
    try:
        for arm in arms:
            row = often.job((SEED, arm, "tiny"))
            q = often.quantities(row)
            assert len(row["seats"]) == 3 and {"many_2", "same_late", "first_early"} <= set(q)
    finally:
        del often.PLANS["tiny"]


def test_a_changed_scene_that_did_not_come_leaves_no_hole() -> None:
    arms = often.PLANS["often"].arms
    often.PLANS["tiny"] = often.Plan(8, 4, 2, 1, arms)  # one visit read: most scenes are not in it
    try:
        rows = [often.job((s, "keep", "tiny")) for s in range(4, 10)]
        assert len({frozenset(often.quantities(r)) for r in rows}) > 1
        assert {k for r in rows for k in often.whole(r)} >= {"many_2", "stands_late"}
        assert not any(k in often.whole(r) for r in rows for k in ("odd_1", "odd_2"))
    finally:
        del often.PLANS["tiny"]
