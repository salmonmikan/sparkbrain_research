"""Hand-run checks: python -m pytest research/context-in-field/code/test_slips.py"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import slips  # noqa: E402
import unsaid  # noqa: E402
from scene import stimuli  # noqa: E402

SEED = 3


def world(slip: float, n: int = 4000) -> dict[str, object]:
    pairs, _ = stimuli(SEED, 4, True)
    rng = np.random.default_rng(SEED)
    return {"pairs": pairs, "slip": slip, "where": rng.integers(0, 4, n).tolist(),
            "order": [[rng.permutation(3).tolist() for _ in range(2)] for _ in range(n)],
            "odd": (rng.random((n, 6)) < slip).astype(int).tolist()}  # fmt: skip


def right(row: dict[str, object], k: int) -> float:
    guess, where = np.array(slips.ideal(row)), np.array(row["where"])
    turn = np.r_[False, where[1:] != where[:-1]]
    return float(np.mean(guess[turn, k] == where[turn]))


def test_the_best_guess_knows_the_scene_without_slips_and_less_with_them() -> None:
    assert right(world(0.0), 0) < 0.05  # nothing has happened yet that tells of the change
    assert right(world(0.0), 2) == 1.0
    assert 0.7 < right(world(0.1), 4) < 0.9
    assert right(world(0.2), 4) < right(world(0.1), 4) < right(world(0.0), 4)


def test_slips_are_the_other_rest_and_every_arm_can_be_read() -> None:
    slips.PLANS["tiny"] = slips.Plan(12, 4, tuple(slips.ARMS), 0.3)
    try:
        rows = {r["arm"]: r for r in slips.job((SEED, tuple(slips.ARMS), "tiny"))}
    finally:
        del slips.PLANS["tiny"]
    assert "odd" not in rows["still"] and rows["still"]["slip"] == 0.0
    assert rows["found"]["odd"] == rows["blind"]["odd"] == rows["told"]["odd"]
    assert 0 < np.mean(rows["found"]["odd"]) < 0.6
    assert len({str(r["where"]) for r in rows.values()}) == 1
    for row in rows.values():
        q = slips.quantities(row)
        assert 0 <= q["scenes"] <= 4 and 0 <= q["best_turn_4"] <= 1
        assert ("taken" in row) == (row["arm"] in ("found", "calm", "still"))


def test_a_going_sure_is_not_started_again() -> None:
    """The same pair over and over: with ``once`` its sure keeps one beat, one spike a round."""
    pairs, _ = stimuli(SEED, 4, True)
    for name, most in (("calm", 1.3), ("found", 9.0)):
        life = unsaid.Found(SEED, slips.ARMS[name].shape, 60000, SEED)
        life.run(3000)
        for _ in range(8):
            life.touch(pairs[0][0], "cue")
            life.run(slips.unsaid.GAP - 2)
            life.touch(pairs[0][1], "rest")
            life.run(1111)
        (sure,) = life.sures.values()
        late = [t for t in sure.fired if t > life.g.t - 800]
        assert 0.7 <= len(late) / 40 <= most, name
