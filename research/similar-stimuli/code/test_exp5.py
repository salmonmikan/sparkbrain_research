"""Hand-run checks: python -m pytest research/similar-stimuli/code/test_exp5.py"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent)]

import exp5  # noqa: E402
import numpy as np  # noqa: E402
from exp5 import ALL, EVERY, FIRST, SLOTS, START, YOUNG, apart, coming, timetable  # noqa: E402
from near import came, clean  # noqa: E402


def test_twelve_different_stimuli() -> None:
    for seed in range(20):
        cues, rests, foils = exp5.world(np.random.default_rng(seed))
        assert len(cues) == len(rests) == ALL and foils
        every = cues + foils
        assert all(apart(x, y) for i, x in enumerate(every) for y in every[:i])
        assert all(not set(c) & set(r) for c, r in zip(cues, rests, strict=True))


def test_who_comes_when() -> None:
    assert coming("few", SLOTS - 1) == coming("add", START - 1) == list(range(FIRST))
    assert coming("add", SLOTS - 1) == list(range(ALL))
    assert coming("swap", START) == [1, 2, 3, 4]
    assert coming("swap", SLOTS - 1) == list(range(ALL - FIRST, ALL))
    for part in exp5.PARTS:
        order = timetable(part, np.random.default_rng(3))
        assert len(order) == SLOTS
        assert all(i in coming(part, slot) for slot, i in enumerate(order))
        count = Counter(order)
        assert min(count.values()) >= 2 * YOUNG
        for n in range(ALL - FIRST) if part != "few" else ():
            here = START + n * EVERY
            assert FIRST + n in order[here : here + ALL]  # it does come when it arrives


def test_asking_changes_nothing() -> None:
    lives = []
    for ask in (False, True):
        life = exp5.exp4.build(7, "second", 60000, 900)
        life.run(3000)
        for _ in range(4):
            life.give(clean((2, 7, 12)), (4, 9, 14), "0")
            life.run(1200)
            if ask:
                came(life, [clean((2, 7, 12))], [(4, 9, 14)], 3, 1)
        lives.append((life.rate, [(s.t, s.fired) for s in life.sparks]))
    assert lives[0] == lives[1]


def test_measure_reads_the_right_stimulus() -> None:
    cues = [[0, 5, 10]] * ALL

    def hits(i: int, n: int) -> list[int]:
        return [n if j == i else 0 for j in range(ALL)]

    here = coming("swap", SLOTS - 1)
    asked = []
    for i in range(ALL):
        for k in exp5.KINDS:
            asked.append(["young", 0, i, k, hits(i, 5 if i < FIRST else 4)])
            asked.append(["end", SLOTS, i, k, hits(i, 10 if i in here else 0)])
    for n in range(ALL - FIRST):
        for i in range(FIRST + n + 1):
            for k in exp5.KINDS:
                asked.append(["arrival", START + n * EVERY, i, k, hits(i, max(0, 9 - n + i))])
    asked += [["end", SLOTS, -1, k, hits(0, 0)] for k in ("foil", "none")]
    row = {"part": "swap", "arm": "second", "asked": asked, "cues": cues, "alive": [4] * 1790,
           "births": [[1, "0", None], [1, "11", None], [1, "1", 9]], "hz": [4.0, 9.0],
           "verdicts": [1, 1]}  # fmt: skip
    q = exp5.measure(row)
    assert np.isclose(q["late_less_first"], -0.1) and np.isclose(q["small_end_coming"], 1)
    assert q["small_end_gone"] == 0 and q["alive_gone"] == 1 and q["alive_each"] == 1
    # n steps after it stopped, stimulus i was asked at arrival i + n: 9 - (i + n) + i
    assert [round(q[f"small_gone_{n}"], 6) for n in range(1, 8)] == [
        0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2,
    ]  # fmt: skip
