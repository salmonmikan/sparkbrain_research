"""Hand-run checks: python -m pytest research/context-in-field/code/test_ring.py"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from exp1 import ARMS, Plan, live, quantities  # noqa: E402
from ring import GAP, OWN, RULE, Life, Ringing, Shape  # noqa: E402
from scene import TAP, stimuli  # noqa: E402

SEED = 5


def visits(life: Life, wheres: str) -> Life:
    pairs, scenes = stimuli(SEED)
    life.run(500)
    for s in map(int, wheres):
        for _ in range(3):
            life.touch(scenes[s], "scene")
            life.run(TAP - 2)
        life.run(600)
        for i in range(3):
            cue, rest = pairs[i + 3 * s]
            life.touch(cue, "cue")
            life.run(GAP - 2)
            life.touch(rest, "XY"[s])
            life.run(900)
    return life


def test_without_rings_it_is_life() -> None:
    one = visits(Ringing(SEED, Shape(rings=False), 40000, SEED), "00110")
    two = visits(Life(SEED, OWN, RULE, 40000, SEED), "00110")
    assert one.rate == two.rate and np.array_equal(one.g.state()["w"], two.g.state()["w"])


def test_a_scene_keeps_one_ring_going() -> None:
    life = visits(Ringing(SEED, Shape(), 60000, SEED), "0110")
    scenes = [set(life.row[list(s)].tolist()) for s in stimuli(SEED)[1]]
    assert [set(e.source.tolist()) for e in life.ears.values()] == scenes
    first, second = life.rings
    assert life.going() == [first]  # the last visit was to scene 0
    before = len(life.rings[first].fired)
    life.run(5000)  # nothing comes
    assert 245 <= len(life.rings[first].fired) - before <= 251  # one spike every 20 ms
    assert life.going() == [first]


def test_a_joining_unit_needs_the_cue_and_its_ring() -> None:
    life = visits(Ringing(SEED, Shape(), 90000, SEED), "00110011")
    pairs, _ = stimuli(SEED)
    first, second = life.rings
    for ring, rows in ((first, (0, 1, 2)), (second, (3, 4, 5))):
        for i in rows:
            places = set(life.row[list(pairs[i][1])].tolist())
            assert any(ring in s.source and set(s.target.tolist()) == places
                       for s in life.at.values())  # fmt: skip
    # scene 1 is going: only units that listen to its ring fire after a cue
    twin = life.g.frozen(1, 200)
    twin.inject([(0, r, 3.0) for r in pairs[0][0]])
    _, u, _ = twin.run(12)
    said = {int(x) for x in u if int(x) in life.at}
    assert said and all(second in life.at[x].source for x in said)
    # and without the cue none does
    _, u, _ = life.g.frozen(2, 200).run(150)
    assert not set(u.tolist()) & set(life.at)


def test_a_short_life_can_be_read() -> None:
    plan = Plan(4, 1, (2,), ("ring",), (100, 1000))
    row = {"arm": "ring", "seed": SEED, **live(SEED, "ring", plan, SEED)}
    got = quantities(row)
    assert {"first_2", "first_end", "first_end_100", "first_cut", "first_swap"} <= set(got)
    assert set(ARMS) == {"ring", "table", "none", "blind", "near6", "near14"}


def test_heard_twice_one_touch_does_not_turn_the_scene() -> None:
    life = visits(Ringing(SEED, Shape(twice=True), 60000, SEED), "0110")
    _, scenes = stimuli(SEED)
    first, second = life.rings
    assert len(life.nods) == 2 and life.going() == [first]
    life.touch(scenes[1], "scene")
    life.run(1500)
    assert life.going() == [first]  # its ear fired, but once
    for _ in range(3):
        life.touch(scenes[1], "scene")
        life.run(TAP - 2)
    life.run(600)
    assert life.going() == [second]


def test_a_door_opens_only_to_a_touch() -> None:
    shape = Shape(twice=True, doors=True, keen=12.0, shun=0.7, hear=2.2)
    life = visits(Ringing(SEED, shape, 60000, SEED), "0110")
    touched = np.array([t["t"] for t in life.touches], float)
    assert len(life.doors) == 16
    said = np.concatenate([d.fired for d in life.doors.values()])
    assert len(said) >= 2 * len(touched)
    late = said - touched[np.searchsorted(touched, said, "right") - 1]
    assert late.min() >= 0 and late.max() <= 2  # the field's own firing opens none
    assert life.going() == [next(iter(life.rings))]


def test_uneven_touches_reach_only_the_scene_and_put_the_old_way_back() -> None:
    from uneven import SPREAD, grow, uneven

    got: list[list[float]] = []

    class Stub:
        def inject(self, rows: list) -> None:
            got.append([r[0] for r in rows])

    even = grow.Growing.inject
    grow.Growing.inject = Stub.inject
    try:
        with uneven((1, 2, 3), np.random.default_rng(0)):
            for _ in range(50):
                grow.Growing.inject(Stub(), [(0, p, 3.0) for p in (1, 2, 3)])
            grow.Growing.inject(Stub(), [(0, p, 3.0) for p in (1, 2, 4)])
        assert grow.Growing.inject is Stub.inject
    finally:
        grow.Growing.inject = even
    assert got[-1] == [0, 0, 0]
    assert {x for g in got[:-1] for x in g} == set(range(SPREAD + 1))


def test_an_uneven_life_can_be_read_and_every_scene_needs_its_own_units() -> None:
    import exp2
    import uneven

    uneven.PLANS["tiny"] = exp2.replace(exp2.PLANS["alike"], visits=8, learn=8, tests=(6, 7, 8))
    try:
        rows = uneven.job((SEED, tuple(uneven.ARMS), "tiny"))
    finally:
        del uneven.PLANS["tiny"]
    for row in rows:
        assert 0 <= uneven.quantities(row)["sparks_kept"] <= 1
        if "heard_by" in row:
            assert len(row["heard_by"]) == len(row["births"])
            came = {s for s in row["heard_by"] if s >= 0}
            assert came <= set(row["where"])  # no unit listens to a scene that never came
    told = next(r for r in rows if r["arm"] == "ring_told")
    share = len({s for s in told["heard_by"] if s >= 0}) / 4
    assert uneven.quantities(told)["sparks_kept"] <= share
    none = {**told, "heard_by": [-1] * len(told["heard_by"])}
    assert uneven.quantities(none)["sparks_kept"] == 0
