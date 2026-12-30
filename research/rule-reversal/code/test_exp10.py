"""Hand-run checks: python -m pytest research/rule-reversal/code/test_exp10.py"""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402
from exp3 import live  # noqa: E402
from exp10 import ARMS, CALM, PLANS, quantities  # noqa: E402
from judge10 import keep  # noqa: E402
from run import TRIES  # noqa: E402
from scene import stimuli  # noqa: E402
from voice import Voice  # noqa: E402

SEED = 7
SMALL = replace(CALM, visits=40, turns=16, gone=8, after=(0, 1))


class Heard(Voice):
    """Writes down every touch."""

    log: list[tuple[tuple[int, ...], str]] = []

    def touch(self, places: tuple[int, ...], label: str) -> dict[str, Any]:
        self.log.append((tuple(places), label))
        return super().touch(places, label)


def test_the_two_worlds_differ_only_in_the_exceptions() -> None:
    assert PLANS["odd"] == replace(PLANS["calm"], odd=0.2)
    logs = []
    for odd in (0.0, 0.2):
        Heard.log = []
        live(SEED, "plain", replace(SMALL, odd=odd), SEED, ARMS, Heard)
        logs.append(Heard.log)
    calm, mixed = logs
    pairs, _ = stimuli(SEED, 4, True)
    where = live(SEED, "plain", SMALL, SEED, ARMS, Voice)["where"]
    each, seen, changed = len(calm) // 40, 0, 0
    for i, (a, b) in enumerate(zip(calm, mixed, strict=True)):
        if a[0] == b[0]:
            continue
        seen += 1
        v = i // each
        assert not b[1].startswith("scene")
        k = next(k for k in range(3) if calm[i - 1][0] == tuple(pairs[k][0]))
        assert b[0] in {tuple(pairs[3 * s + k][1]) for s in range(4)}
        if where[v] == 0 and v >= 16:  # after the change the exception is the old rest
            assert b[0] == tuple(pairs[k][1])
            changed += 1
    assert 0.1 < seen / (40 * 6) < 0.3 and changed > 0


def test_right_counts_every_scene_alike() -> None:
    pairs, _ = stimuli(SEED, 4, True)
    rests = [tuple(p[1]) for p in pairs]
    row = live(
        SEED, "plain", replace(CALM, visits=8, turns=2, gone=0, after=(0,)), SEED, ARMS, Voice
    )
    hits = row["tests"][0]["hits"]
    full = {"hits": hits, "alive": 6}
    q = quantities({**row, "tests": [full] * 5})
    assert np.isclose(q["right"], (q["new_4"] + 3 * q["others_4"]) / 4)
    assert len(rests) == 12 and TRIES > 0


def test_which_form_to_keep() -> None:
    assert keep([0.05, 0.01, 0.09]) == "voice"
    assert keep([-0.05, -0.09, -0.01]) == "plain"
    assert keep([0.0, -0.03, 0.03]).startswith("plain, the simpler")
    assert keep([0.02, -0.03, 0.07]) == "undecided"
