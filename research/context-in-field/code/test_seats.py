"""Hand-run checks: python -m pytest research/context-in-field/code/test_seats.py"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import seats  # noqa: E402
from scene import TAP, stimuli  # noqa: E402
from seats import Loose, Seats  # noqa: E402

SEED = 9


def visits(life: Seats, which: list[int], pause: int = 900) -> None:
    scenes = stimuli(SEED, 4, True)[1]
    for s in which:
        for tap in range(3):
            life.run((TAP - 2) * (tap > 0))
            life.touch(scenes[s], f"scene{s}")
        life.run(pause)


def of(life: Seats) -> list[int]:
    """The scene each ear stands for, -1 if none."""
    place = {int(u): p for p, u in enumerate(life.row)}
    key = [sorted(s) for s in stimuli(SEED, 4, True)[1]]
    ears = [sorted(place[u] for u in e.source.tolist()) for e in life.ears.values()]
    return [key.index(e) if e in key else -1 for e in ears]


def grown(shape: Loose) -> Seats:
    life = Seats(SEED, shape, 400000, SEED)
    life.run(3000)
    visits(life, [0, 1, 2] * 4)
    return life


def test_the_field_holds_what_is_written_down() -> None:
    life = grown(Loose(many=3, slack=20.0))
    s = life.g.state()
    for ear in life.ears:
        for doors, mine in ((life.doors, life.w), (life.slow, life.v)):
            got = [s["w"][(s["src"] == d) & (s["dst"] == ear)].sum() for d in doors]
            assert np.allclose(got, mine[ear] * life.birth.threshold)


def test_an_ear_nobody_calls_takes_a_new_scene_and_the_others_keep_theirs() -> None:
    life = grown(Loose(many=3, slack=20.0))
    before = of(life)
    assert sorted(before) == [0, 1, 2]
    visits(life, [1, 2] * 30)
    assert of(life) == before  # not called, but nobody wanted its place
    visits(life, [3, 1, 2] * 4)
    assert of(life) == [3 if s == 0 else s for s in before]


def test_without_slack_a_new_scene_finds_no_ear() -> None:
    life = grown(Loose(many=3))
    before = of(life)
    visits(life, [1, 2] * 30)
    visits(life, [3, 1, 2] * 4)
    assert of(life) == before


def test_an_ear_not_called_still_knows_its_scene() -> None:
    life = grown(Loose(many=3, slack=20.0))
    before = of(life)
    visits(life, [1, 2] * 30)
    visits(life, [0])
    assert of(life) == before
    assert before[list(life.ears).index(life.ear_of[life.stands])] == 0


def test_a_short_life_of_every_arm_can_be_read() -> None:
    seats.PLANS["tiny"] = seats.Plan(8, 8, tuple(seats.ARMS))
    try:
        rows = seats.job((SEED, tuple(seats.ARMS), "tiny"))
    finally:
        del seats.PLANS["tiny"]
    for row in rows:
        q = seats.quantities(row)
        assert 0 <= q["kept_first"] <= 1
        assert ("still_known" in q) == (row["arm"] not in ("doors", "ring_told"))
        assert ("new_heard" in q) == (row["arm"] != "unasked")
