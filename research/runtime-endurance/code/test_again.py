"""again.py: the same cues all day, other sets never share one of them."""

from __future__ import annotations

import again
import judge4
import numpy as np
import wobble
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


def test_a_changed_cue() -> None:
    cue, half, rng = (1, 4, 6), np.arange(8), np.random.default_rng(3)
    size = {"other": (3, 2), "less": (2, 2), "more": (4, 3)}  # places, of them its own
    for how, (n, own) in size.items():
        seen = {wobble.wobbled(cue, half, rng, how) for _ in range(300)}
        assert {(len(set(c)), len(set(c) & set(cue))) for c in seen} == {(n, own)}
        assert len(seen) == {"other": 15, "less": 3, "more": 5}[how]
        assert all(set(c) <= set(range(8)) for c in seen)


def test_a_pair_counts_as_heard_only_when_the_right_one_speaks() -> None:
    a, b, c = (0, 1, 2), (3, 4, 5), (5, 6, 7)
    r0, r1 = [((2, 1, 0), (8, 9, 10))], [((2, 1, 0), (11, 12, 13))]
    s = [(b, (9, 10, 11)), (c, (12, 13, 14))]
    ears = [[list(a), [8, 9, 10], 1], [list(a), [11, 12, 13], 0], [list(b), [9, 10, 11], 0]]
    got = judge4.heard({"now": 1, "ears": ears}, [r0, r1], s)
    assert got == {"ear_R": 1.0, "ear_R_off": 1.0, "ear_S": 0.5}
    assert judge4.heard({"now": 0, "ears": ears}, [r0, r1], s)["ear_R"] == 0.0
