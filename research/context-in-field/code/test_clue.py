"""Hand-run checks: python -m pytest research/context-in-field/code/test_clue.py"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import clue  # noqa: E402
from scene import GAP, TAP, stimuli  # noqa: E402

SEED = 9


class World:
    """A life, and hands to touch it with."""

    def __init__(self, arm: str, total: int = 400000) -> None:
        self.pairs, self.scenes = stimuli(SEED, 4, True)
        self.life: Any = clue.Clued(SEED, clue.ARMS[arm].shape, total, SEED)
        self.life.run(3000)

    def tell(self, scene: int) -> None:
        for tap in range(3):
            self.life.run((TAP - 2) * (tap > 0))
            self.life.touch(self.scenes[scene], f"scene{scene}")
        self.life.run(1000)

    def pair(self, scene: int, i: int) -> None:
        cue, rest = self.pairs[i + 3 * scene]
        self.life.touch(cue, "cue")
        self.life.run(GAP - 2)
        self.life.touch(rest, f"{'XYZW'[scene]}{i}")
        self.life.run(1000)

    def memos(self) -> set[tuple[Any, Any]]:
        w = self.life
        return {w.witness[u][1:] for u, m in w.memos.items() if m.fired[-1:] > [w.g.t - 30]}


@pytest.fixture(scope="module")
def grown() -> World:
    w = World("clue")
    for _ in range(4):
        for scene in range(4):
            w.tell(scene)
            for i in (0, 1, 2):
                w.pair(scene, i)
    return w


def test_a_memo_says_what_followed_its_cue_until_the_scene_is_turned(grown: World) -> None:
    w = grown
    assert len(w.life.witness) == 6
    w.tell(0)
    assert w.memos() == set()
    w.pair(0, 0)
    assert w.memos() == {tuple(map(tuple, w.pairs[0]))}
    other = next(s for s in (1, 2, 3) if w.pairs[3 * s][1] != w.pairs[0][1])
    w.pair(other, 0)
    assert w.memos() == {tuple(map(tuple, w.pairs[3 * other]))}
    w.tell(1)
    assert w.memos() == set()


def test_a_memo_speaks_for_the_scenes_that_have_its_pair(grown: World) -> None:
    life, pairs = grown.life, grown.pairs
    ring = {}
    for s in range(4):
        grown.tell(s)
        ring[s] = life.ear_of[life.stands]
    assert len(set(ring.values())) == 4
    for u, (_, cue, rest) in life.witness.items():
        for s in range(4):
            has = any((tuple(c), tuple(r)) == (cue, rest) for c, r in pairs[3 * s : 3 * s + 3])
            assert (life.says[u][ring[s]] > 0) == has


def test_without_clues_nothing_is_added() -> None:
    w = World("deaf")
    w.tell(0)
    w.pair(0, 0)
    assert not w.life.witness and not w.life.memos and not w.life.hints


def test_every_arm_can_be_read() -> None:
    clue.PLANS["tiny"] = clue.Plan(4, 8, tuple(clue.ARMS))
    try:
        rows = clue.job((SEED, ("clue", "deaf", "ring_told"), "tiny"))
    finally:
        del clue.PLANS["tiny"]
    for row in rows:
        q = clue.quantities(row)
        assert 0 <= q["end"] <= 1
        assert len(row["reads"]) == 3 * 8
