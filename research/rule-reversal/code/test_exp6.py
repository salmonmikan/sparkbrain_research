"""Hand-run checks: python -m pytest research/rule-reversal/code/test_exp6.py"""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from doubt import Doubt  # noqa: E402
from exp4 import WAY, Plan  # noqa: E402
from exp5 import ARMS as FORMER  # noqa: E402
from exp6 import ARMS, PLANS, live, quantities  # noqa: E402
from scene import GAP, TAP, stimuli  # noqa: E402
from test_scene import visits  # noqa: E402
from weigh import Weigh, Weighing  # noqa: E402

SEED = 7
WEIGH: Weighing = ARMS["weigh"].way  # type: ignore[assignment]


def life(way: Weighing = WEIGH, wheres: str = "00110011") -> Weigh:
    return visits(Weigh(SEED, way, 200000, SEED), wheres)  # type: ignore[return-value]


def cues(x: Weigh, rule: int, order: tuple[int, ...] = (0, 1, 2)) -> None:
    pairs, _ = stimuli(SEED)
    for i in order:
        cue, rest = pairs[i + 3 * rule]
        x.touch(cue, "cue")
        x.run(GAP - 2)
        x.touch(rest, "XY"[rule])
        x.run(900)


def scene(x: Weigh, which: int) -> None:
    for _ in range(3):
        x.touch(stimuli(SEED)[1][which], "scene")
        x.run(TAP - 2)
    x.run(600)


def test_the_old_arms_are_those_of_experiment_5() -> None:
    plan = Plan(20, 0, 2, (10,), ("plain",), more=(1000,))
    for arm in ("plain", "doubt", "told"):
        old = live(SEED, arm, plan, SEED, FORMER, Doubt)
        new = live(SEED, arm, plan, SEED, ARMS, Weigh)
        assert old == new
    assert WAY.each == WEIGH.each and WAY.ends == WEIGH.ends


def test_one_miss_is_enough_when_another_scene_fits_and_nothing_is_written_yet() -> None:
    x = life()
    first, second = x.marks
    scene(x, 1)
    assert x.stands == second
    before = dict(x.levels[second])
    cues(x, 0, (0,))
    assert x.stands == first
    assert [d[1:] for d in x.doubts] == [(second, first)]
    assert max(abs(x.levels[second][u] - h) for u, h in before.items()) < 0.1


def test_hits_and_misses_are_added_up_and_all_goes_into_the_better_scene() -> None:
    x = life(replace(WEIGH, trust=3.0))
    first, second = x.marks
    scene(x, 1)
    level = {s: dict(x.levels[s]) for s in (first, second)}
    cues(x, 0, (0,))
    cues(x, 1, (1,))  # an exception in between: two misses in a row never come
    assert x.stands == second
    cues(x, 0, (2, 0))
    assert x.stands == first and len(x.noted) == 4
    scene(x, 1)  # the visit is over
    assert not x.noted and x.stands == second
    pairs, _ = stimuli(SEED)
    for s in x.at.values():
        i = next(i for i in range(3) if x.shares(s.source, x.row[list(pairs[i][0])]))
        assert x.levels[second][s.unit] == pytest.approx(level[second][s.unit], abs=0.1)
        by = {0: -0.6, 1: 0.3, 2: -0.3}[i] * (1 if s.label[0] == "X" else -1)
        want = np.clip(level[first][s.unit] + by, *WEIGH.ends)
        assert x.levels[first][s.unit] == pytest.approx(want, abs=0.1)


def test_a_scene_that_keeps_having_other_rests_is_believed_in_the_end() -> None:
    x = life(replace(WEIGH, gives_in=3))
    second = list(x.marks)[1]
    for _ in range(12):
        scene(x, 1)
        cues(x, 0)
    held = {s.label for s in x.at.values() if x.levels[second].get(s.unit, 0.0) >= 0.5}
    assert x.stands == second and held == {"Y"}


def test_listens_writes_like_told_but_has_to_hear() -> None:
    plan = Plan(16, 0, 2, (8,), ("told",), more=(1000,))
    told, ears = (live(SEED, a, plan, SEED, ARMS, Weigh) for a in ("told", "listens"))
    assert told["births"] == ears["births"] and told["hz"] == ears["hz"]
    assert min(told["stood"]) == min(ears["stood"]) == 1
    assert all(min(t["right"]) == 12 for t in told["tests"][1:])


def test_listens_hears_in_a_reading_and_told_does_not() -> None:
    pairs, scenes = stimuli(SEED)
    for told, listens in ((True, False), (True, True)):
        x = life(replace(WEIGH, told=told, listens=listens))
        first, second = x.marks
        x.change(first)
        cue = [pairs[0][0]]
        _, silent = x.ask((), cue, (400,), 4, 1, 3)
        _, touched = x.ask(scenes[1], cue, (400,), 4, 1, 3)
        assert set(silent.ravel().tolist()) == {first}
        assert set(touched.ravel().tolist()) == {second if listens else first}
        assert x.stands == first


def test_every_reading_of_listens_starts_from_the_scene_the_life_is_in(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    held: list[int | None] = []
    ask = Weigh.ask
    monkeypatch.setattr(Weigh, "ask", lambda x, *a: (held.append(x.stands), ask(x, *a))[1])
    plan = Plan(6, 0, 1, (5,), ("listens",), more=(1000,))
    live(SEED, "listens", plan, SEED, ARMS, Weigh)
    assert len(held) == 4 and None not in held
    assert held[0] == held[1] and held[2] == held[3]


def test_a_short_life_can_be_read() -> None:
    plan = replace(PLANS["alike"], visits=200, learn=40, tests=(40, 120))
    q = quantities(live(SEED, "weigh", plan, SEED, ARMS, Weigh))
    assert 0 <= q["back_heard"] <= 1 and q["cue3"] >= 0.5
