"""Hand-run checks: python -m pytest research/context-in-field/code/test_unsaid.py"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import unsaid  # noqa: E402
from scene import GAP, stimuli  # noqa: E402

SEED = 3


class World:
    """A life in which no scene is ever touched, and hands to touch it with."""

    def __init__(self, total: int = 1700000) -> None:
        self.pairs, _ = stimuli(SEED, 4, True)
        self.life: Any = unsaid.Found(SEED, unsaid.ARMS["found"].shape, total, SEED)
        self.life.run(3000)
        self.rng = np.random.default_rng(SEED)

    def pause(self) -> None:
        self.life.run(int(self.rng.integers(900, 1500)))

    def visit(self, scene: int, cues: tuple[int, ...] = (0, 1, 2, 0, 1, 2)) -> None:
        for i in cues:
            cue, rest = self.pairs[i + 3 * scene]
            self.life.touch(cue, "cue")
            self.life.run(GAP - 2)
            self.life.touch(rest, f"{'XYZW'[scene]}{i}")
            self.pause()

    def three(self, scene: int) -> set[Any]:
        return {(tuple(c), tuple(r)) for c, r in self.pairs[3 * scene : 3 * scene + 3]}

    def took(self) -> list[set[Any]]:
        return [{self.life.witness[u][1:] for u in on} for _, _, on in self.life.taken]


@pytest.fixture(scope="module")
def grown() -> World:
    w = World()
    for scene in w.rng.integers(0, 4, 160).tolist():
        w.visit(scene, tuple(i for _ in range(2) for i in w.rng.permutation(3).tolist()))
        if len(w.life.taken) >= 4:
            break
    return w


def test_seats_are_taken_by_the_pairs_of_a_scene(grown: World) -> None:
    life, took = grown.life, grown.took()
    assert sum(grown.three(s) in took for s in range(4)) >= 3  # one may start with fewer pairs
    assert all(any(t <= grown.three(s) for s in range(4)) for t in took)
    assert len(life.free) == len(life.hints) - len(life.taken)


def test_the_same_ring_goes_when_a_scene_is_back(grown: World) -> None:
    rings = []
    for _ in range(2):
        for s in range(4):
            grown.visit(s)
            rings.append(grown.life.stands)
    assert rings[:4] == rings[4:]
    assert len(set(rings)) == 4 and all(r in grown.life.ear_of for r in rings)


def test_a_rest_from_elsewhere_stops_the_ring_and_nothing_is_born_under_it(grown: World) -> None:
    w, life = grown, grown.life
    w.visit(0)
    ring = life.stands
    i = next(i for i in range(3) if w.pairs[i][1] != w.pairs[i + 3][1])
    here = {s.unit for s in life.sparks if ring in s.source}
    w.visit(1, (i,))
    assert life.going() == []
    assert {s.unit for s in life.sparks if ring in s.source} == here


def test_every_arm_can_be_read() -> None:
    unsaid.PLANS["tiny"] = unsaid.Plan(12, 4, tuple(unsaid.ARMS))
    try:
        rows = unsaid.job((SEED, tuple(unsaid.ARMS), "tiny"))
    finally:
        del unsaid.PLANS["tiny"]
    for row in rows:
        q = unsaid.quantities(row)
        assert 0 <= q["scenes"] <= 4
        assert len(row["reads"]) == 3 * 4
        assert ("taken" in row) == (row["arm"] in ("found", "hasty", "loud"))
