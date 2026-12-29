"""Hand-run checks: python -m pytest research/rule-reversal/code/test_scene.py"""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from exp3 import ARMS, KNOWS, Plan, live, quantities  # noqa: E402
from scene import GAP, TAP, Placed, Scenes, stimuli  # noqa: E402
from turn import Turning, Way  # noqa: E402

SEED = 7


def visits(life: Turning, wheres: str, seed: int = SEED) -> Turning:
    pairs, scenes = stimuli(seed)
    if not life.g.t:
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


def test_without_scenes_it_is_turn() -> None:
    way = {"hold": "late", "each": 0.3}
    one = visits(Scenes(SEED, Placed(**way), 40000, SEED), "00110")
    two = visits(Turning(SEED, Way(**way), 40000, SEED), "00110")
    assert one.rate == two.rate and np.array_equal(one.g.state()["w"], two.g.state()["w"])
    assert one.held == two.held and not one.marks


def test_only_a_touch_that_came_alone_gets_a_scene() -> None:
    life = visits(Scenes(SEED, KNOWS, 60000, SEED), "0011")
    scenes = [set(life.row[list(s)].tolist()) for s in stimuli(SEED)[1]]
    assert [set(m.source.tolist()) for m in life.marks.values()] == scenes
    assert not set(life.marks) & set(life.at)  # beside the units that say what follows
    first, second = life.marks
    assert life.stands == second
    visits(life, "0")
    assert life.stands == first


def test_a_unit_is_held_back_where_it_does_not_belong() -> None:
    life = visits(Scenes(SEED, KNOWS, 90000, SEED), "00110011")
    first, second = life.marks
    for unit, spark in life.at.items():
        mine, not_mine = (first, second) if spark.label == "X" else (second, first)
        assert life.levels[mine].get(unit, 0.0) < 0.5 <= life.levels[not_mine][unit]


def test_older_units_start_held_back_in_a_scene_that_becomes_known_later() -> None:
    pairs, scenes = stimuli(SEED)
    for older, level in ((False, 0.0), (True, 1.25)):
        life = visits(Scenes(SEED, replace(KNOWS, older=older), 60000, SEED), "00")
        before = list(life.at)
        life.touch(scenes[1], "scene")
        life.run(TAP - 2)
        life.touch(scenes[1], "scene")  # now the first of these two is known to have come alone
        second = list(life.marks)[1]
        assert life.stands == second and len(before) >= 3
        assert [life.levels[second].get(unit, 0.0) for unit in before] == [level] * len(before)


def test_settled_wants_two_in_half_a_second() -> None:
    life = Scenes(SEED, KNOWS, 1000, SEED)
    assert life.settled([]) == life.settled([10.0]) == life.settled([10.0, 15.0]) == -np.inf
    assert life.settled([10.0, 700.0]) == -np.inf
    assert life.settled([10.0, 210.0, 900.0]) == 210.0
    life = Scenes(SEED, replace(KNOWS, sure=False), 1000, SEED)
    assert life.settled([10.0, 210.0, 900.0]) == 900.0


def test_reading_leaves_the_life_as_it_was() -> None:
    one, two = (visits(Scenes(SEED, KNOWS, 60000, SEED), "0011") for _ in range(2))
    pairs, scenes = stimuli(SEED)
    cues = [p[0] for p in pairs[:3]]
    hits, stood = one.ask(scenes[0], cues, (100, 1000), 4, 5, 3)
    again, _ = one.ask(scenes[0], cues, (100, 1000), 4, 5, 3)
    assert hits.shape == (2, 3, 16, 2) and np.array_equal(hits, again)
    assert (stood == next(iter(one.marks))).mean() > 0.5
    visits(one, "01"), visits(two, "01")
    assert one.rate == two.rate and np.array_equal(one.g.state()["w"], two.g.state()["w"])


def test_a_life_and_its_numbers() -> None:
    plan = Plan(4, 2, 2, (2,), ("scene",), more=(100, 1000))
    row = live(SEED, "scene", plan, SEED)
    assert row["where"] == [0, 0, 1, 1] and len(row["stood"]) == 24
    q = quantities(row)
    assert {"first_2", "first0_2", "first_end", "other_end", "stood"} <= set(q)
    assert set(ARMS) == {"own", "late", "scene", "older", "blind", "once", "near"}
