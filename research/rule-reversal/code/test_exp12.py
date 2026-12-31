"""Hand-run checks: python -m pytest research/rule-reversal/code/test_exp12.py"""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402
from exp3 import live  # noqa: E402
from exp11 import Kept  # noqa: E402
from exp12 import AFTER, ARMS, EVERY, FLIPS, PLANS, Watched, quantities  # noqa: E402

SEED = 7
SMALL = replace(PLANS["flips"], visits=60, turns=12, after=(0, 2), flip=3, flips=3)


def test_scene_0_changes_there_and_back_and_the_others_do_not() -> None:
    row = live(SEED, "plain", SMALL, SEED, ARMS, Kept)
    said = [b[1] for b in row["births"]]
    assert row["where"][SMALL.turns] == 0 and any(x[0] != "X" for x in said)
    again = live(SEED, "plain", replace(SMALL, flips=1, flip=0), SEED, ARMS, Kept)
    assert again["where"] == row["where"] and again["hz"] != row["hz"]
    whole = live(SEED, "plain", replace(SMALL, flips=1), SEED, ARMS, Kept)
    assert whole == again  # one change that stays is the plan without flips


def test_every_wiring_of_the_run_has_visits_enough() -> None:
    p = PLANS["flips"]
    for seed in (*range(6300, 6324), *range(7600, 7632), *range(7700, 7732)):
        rng = np.random.default_rng([seed, 32])
        where = rng.integers(0, p.scenes, p.visits)
        where[p.turns] = 0
        assert (where[p.turns :] == 0).sum() > EVERY * FLIPS == max(AFTER)


def test_numbers() -> None:
    row = live(SEED, "hush", replace(SMALL, after=(0, 1, 2)), SEED, ARMS, Kept)
    q = quantities(
        {**row, "tests": (row["tests"] * 4)[: 2 * FLIPS + 2], "quiet": [[3]] * (2 * FLIPS + 2)}
    )
    assert all(0 <= q[k] <= 1 for k in ("now_4", "now_16", "early_16", "late_16", "stuck"))
    assert q["quiet_end"] == 3 and q["piles"] == 0


def test_watching_changes_nothing() -> None:
    row = live(SEED, "hush", SMALL, SEED, ARMS, Kept)
    assert live(SEED, "hush", SMALL, SEED, ARMS, Watched) == row
    assert len(Watched.last.piled) == SMALL.scenes * len(row["tests"])
