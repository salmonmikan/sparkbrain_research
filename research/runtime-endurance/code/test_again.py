"""again.py: the same cues all day, other sets never share one of them."""

from __future__ import annotations

import again
import numpy as np
from day import World


def _cues(its: list) -> set:
    return {tuple(sorted(p[0])) for p in its}


def test_fresh_shares_no_cue() -> None:
    world, rng = World(3), np.random.default_rng(3)
    first = again.draw(rng, world.halves)
    for _ in range(50):
        assert not _cues(again.fresh(rng, world, first)) & _cues(first)


def test_two_hours(monkeypatch) -> None:
    felt: dict[str, set] = {}

    def come(life, which, label, ms, rng) -> None:
        felt.setdefault(label[:2] if label[0] == "R" else label, set()).update(
            (tuple(sorted(a)), tuple(sorted(b))) for a, b in which
        )
        life.run(ms // 100)

    monkeypatch.setattr(again, "come", come)
    monkeypatch.setattr(again, "ask", lambda life, sets, seed: [[0.0, 0.0] for _ in sets])
    out = again.lived(("refill-stay", "three", 5, 3))
    assert [h["now"] for h in out["hours"]] == [0, 1, 2]
    cues = [{a for a, _ in felt[f"R{k}"]} for k in range(3)]
    assert cues[0] == cues[1] == cues[2]
    assert not felt["R0"] & felt["R1"] | felt["R1"] & felt["R2"]
    assert not {a for a, _ in felt["S"]} & cues[0]
