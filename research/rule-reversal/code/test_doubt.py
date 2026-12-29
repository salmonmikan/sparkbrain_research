"""Hand-run checks: python -m pytest research/rule-reversal/code/test_doubt.py"""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from doubt import Doubt  # noqa: E402
from exp3 import KNOWS  # noqa: E402
from exp4 import ARMS, Doubting, Plan, job, live, quantities  # noqa: E402
from scene import GAP, TAP, Scenes, stimuli  # noqa: E402
from test_scene import visits  # noqa: E402

SEED = 7
WAY: Doubting = ARMS["doubt"].way  # type: ignore[assignment]


def life(way: Doubting = WAY, wheres: str = "00110011") -> Doubt:
    return visits(Doubt(SEED, way, 200000, SEED), wheres)  # type: ignore[return-value]


def cues(x: Doubt, rule: int, order: tuple[int, ...] = (0, 1, 2)) -> None:
    """Cues with the rests of ``rule``, no scene touched before them."""
    pairs, _ = stimuli(SEED)
    for i in order:
        cue, rest = pairs[i + 3 * rule]
        x.touch(cue, "cue")
        x.run(GAP - 2)
        x.touch(rest, "XY"[rule])
        x.run(900)


def test_without_doubt_it_is_scene() -> None:
    one = life(ARMS["plain"].way)  # type: ignore[arg-type]
    two = visits(Scenes(SEED, replace(KNOWS, older=True), 200000, SEED), "00110011")
    assert one.rate == two.rate and np.array_equal(one.g.state()["w"], two.g.state()["w"])
    assert one.levels == two.levels and one.stands == two.stands


def test_a_misheard_scene_is_doubted_after_two_misses_and_keeps_its_levels() -> None:
    for name, kept in (("doubt", True), ("plain", False)):
        x = life(ARMS[name].way)  # type: ignore[arg-type]
        first, second = x.marks
        assert x.stands == second
        before = dict(x.levels[second])
        cues(x, 0)  # what belongs to the first scene comes; its scene was not heard
        assert (x.stands == first) == kept
        moved = max(abs(x.levels[second][u] - h) for u, h in before.items())
        assert (moved < 0.1) == kept  # it only wore off a little
        assert [d[1:] for d in x.doubts] == [(second, first)] * kept


def test_one_miss_between_hits_is_an_exception_and_is_written_down() -> None:
    x = life()
    second = x.stands
    pairs, _ = stimuli(SEED)
    cues(x, 0, (0,))
    assert len(x.open) == 1 and x.stands == second and not x.doubts
    wrong = next(s for s in x.at.values() if s.label == "Y"
                 and x.shares(s.source, x.row[list(pairs[0][0])]))  # fmt: skip
    was = x.levels[second][wrong.unit]
    cues(x, 1, (1,))
    assert not x.open and x.stands == second
    assert x.levels[second][wrong.unit] == pytest.approx(was + 0.3, abs=0.05)


def test_a_scene_doubted_often_enough_is_believed() -> None:
    pairs, scenes = stimuli(SEED)
    x = life(replace(WAY, gives_in=3))
    second = list(x.marks)[1]
    for _ in range(12):  # heard clearly every time, but with the rests of the first scene
        for _ in range(3):
            x.touch(scenes[1], "scene")
            x.run(TAP - 2)
        x.run(600)
        cues(x, 0)
    assert sum(d[1] == second for d in x.doubts) == 3 and x.stands == second
    held = {s.label for s in x.at.values() if x.levels[second].get(s.unit, 0.0) >= 0.5}
    assert held == {"Y"}


def test_told_hears_nothing() -> None:
    plan = Plan(4, 2, 2, (2,), ("told",))
    row = live(SEED, "told", plan, SEED, ARMS, Doubt)
    assert min(row["stood"]) == 1 and all(min(t["right"]) == 12 for t in row["tests"][1:])


def test_after_the_change_each_scene_has_the_rests_of_the_other() -> None:
    plan = Plan(4, 2, 1, (2,), ("plain",), swap=2)
    row = live(SEED, "plain", plan, SEED, ARMS, Doubt)
    assert [b[1][0] for b in row["births"]] == ["X"] * 3  # scene 1 now has the rests of scene 0
    assert quantities(row)["doubted"] == 0
    assert job.__module__ == "exp4"
