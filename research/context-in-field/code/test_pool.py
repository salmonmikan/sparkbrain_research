"""Hand-run checks: python -m pytest research/context-in-field/code/test_pool.py"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import exp2  # noqa: E402
import handed  # noqa: E402
from handed import LatePool, Pool  # noqa: E402
from scene import TAP, stimuli  # noqa: E402

SEED = 9


def grown(shape: Pool, visits: int) -> tuple[LatePool, list[tuple[int, ...]]]:
    life = LatePool(SEED, shape, 60000, SEED)
    scenes = stimuli(SEED, 4, True)[1]
    life.run(3000)
    for v in range(visits):
        for tap in range(3):
            life.run((TAP - 2) * (tap > 0))
            life.touch(scenes[v % 4], f"scene{v % 4}")
        life.run(900)
    return life, scenes


def places(life: LatePool) -> list[tuple[int, ...]]:
    of = {int(u): p for p, u in enumerate(life.row)}
    return [tuple(sorted(of[int(u)] for u in e.source)) for e in life.ears.values()]


def test_all_ears_are_alike_until_something_is_touched_again_and_again() -> None:
    life, _ = grown(Pool(), 0)
    assert all((w == Pool().open).all() for w in life.w.values())
    assert not life.going() and not life.learned
    s = life.g.state()
    order = list(life.ears)
    for ear in order:  # what is written down is what the field holds
        got = [s["w"][(s["src"] == d) & (s["dst"] == ear)].sum() for d in life.doors]
        assert np.allclose(got, life.w[ear] * life.birth.threshold)


def test_each_scene_gets_one_ear_and_its_ring_goes() -> None:
    life, scenes = grown(Pool(), 12)
    ears = places(life)
    assert all(ears.count(tuple(sorted(s))) == 1 for s in scenes)
    assert ears.count(()) == 4
    for v in (2, 0):
        for tap in range(3):
            life.run((TAP - 2) * (tap > 0))
            life.touch(scenes[v], f"scene{v}")
        life.run(500)
        ring = life.stands
        assert set(life.marks[ring].source.tolist()) == set(life.row[list(scenes[v])].tolist())


def test_a_cue_and_its_rest_touched_once_take_no_ear() -> None:
    life = LatePool(SEED, Pool(), 60000, SEED)
    pairs = stimuli(SEED, 4, True)[0]
    life.run(3000)
    for k in range(12):
        life.touch(pairs[k % 3][0], "X0:cue")
        life.run(23)
        life.touch(pairs[k % 3][1], "X0")
        life.run(1000)
    assert not life.learned and not life.going()


def test_without_the_step_no_ear_changes() -> None:
    life, _ = grown(Pool(step=0.0), 8)
    assert not life.learned and set(places(life)) == {()}


def test_a_short_life_of_every_arm_can_be_read() -> None:
    handed.PLANS["tiny"] = exp2.replace(
        exp2.PLANS["alike"], visits=8, learn=8, tests=(6, 7, 8), arms=tuple(handed.ARMS)
    )
    try:
        rows = handed.job((SEED, tuple(handed.ARMS), "tiny"))
    finally:
        del handed.PLANS["tiny"]
    for row in rows:
        q = handed.quantities(row)
        assert 0 <= q["sparks_kept"] <= 1
        if row["arm"] == "pool":
            assert 0 <= q["one_each"] <= 1 and q["taken"] <= 8
