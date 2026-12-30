"""Hand-run checks: python -m pytest research/rule-reversal/code/test_exp7.py"""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import exp6  # noqa: E402
from exp3 import Plan, live  # noqa: E402
from exp7 import ARMS, PLANS, WEIGH, quantities  # noqa: E402
from scene import TAP, stimuli  # noqa: E402
from test_exp6 import cues, scene  # noqa: E402
from voice import Voice, Voicing  # noqa: E402
from weigh import Weigh  # noqa: E402

SEED = 7


def life(way: Voicing) -> Voice:
    x = Voice(SEED, way, 90000, SEED)
    x.run(500)
    for s in (0, 1) * 3:
        scene(x, s)
        cues(x, s)
    scene(x, 0)
    return x


def held(x: Voice, unit: int) -> set[str]:
    return {s.label for s in x.at.values() if x.levels[unit].get(s.unit, 0.0) >= 0.5}


def lose(x: Voice, times: int) -> None:
    """The second scene is touched, and the rests of the first come."""
    for _ in range(times):
        scene(x, 1)
        cues(x, 0)
    scene(x, 0)


@pytest.mark.parametrize("arm", ["plain", "doubt", "weigh"])
def test_without_the_new_choice_it_is_experiment_6(arm: str) -> None:
    plan = Plan(16, 0, 2, (8,), (arm,), more=(1000,))
    one = live(SEED, arm, plan, SEED, exp6.ARMS, Weigh)
    assert one == live(SEED, arm, plan, SEED, ARMS, Voice)


def test_a_scene_heard_clearly_is_not_given_up() -> None:
    x = life(replace(WEIGH, clear=0))
    second, before = list(x.marks)[1], list(x.doubts)
    scene(x, 1)
    assert x.only_one() and x.stands == second
    cues(x, 0)
    assert x.stands == second and x.doubts == before


def test_if_two_scenes_fired_it_is_doubted_as_before() -> None:
    x = life(replace(WEIGH, clear=0))
    first, second = x.marks
    scene(x, 1)
    x.marks[first].fired.append(x.named - TAP)
    assert not x.only_one()
    cues(x, 0)
    assert x.stands == first


def test_two_clear_losses_are_enough_and_unclear_ones_are_not() -> None:
    for clear, times, done in ((8, 1, False), (8, 9, True), (1, 9, False)):
        x = life(replace(WEIGH, clear=clear))
        second = list(x.marks)[1]
        lose(x, times)
        assert ("Y" in held(x, second)) is done


def test_a_visit_counts_once_if_two_scenes_fired(monkeypatch: pytest.MonkeyPatch) -> None:
    x = life(replace(WEIGH, clear=8))
    second = list(x.marks)[1]
    lose(x, 1)
    assert x.row_of[second] == 8 and [s for _, s in x.lost] == [second]
    monkeypatch.setattr(Voice, "only_one", lambda _: False)
    lose(x, 1)
    assert x.row_of[second] == 9 and len(x.lost) == 1


def test_a_short_life_can_be_read() -> None:
    plan = replace(PLANS["alike"], visits=200, learn=40, tests=(40, 120))
    q = quantities(live(SEED, "voice", plan, SEED, ARMS, Voice))
    assert 0 <= q["back_heard"] <= 1 and q["cue3"] >= 0.5


def test_the_readings_do_not_know_the_scene_by_other_means() -> None:
    _, scenes = stimuli(SEED)
    x = life(replace(WEIGH, clear=0))
    _, at = x.ask(scenes[1], [stimuli(SEED)[0][0][0]], (400,), 4, 1, 3)
    assert set(at.ravel().tolist()) <= set(x.marks)
