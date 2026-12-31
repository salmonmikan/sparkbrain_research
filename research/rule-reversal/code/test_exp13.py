"""Hand-run checks: python -m pytest research/rule-reversal/code/test_exp13.py"""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402
from exp3 import live  # noqa: E402
from exp12 import ARMS, Watched  # noqa: E402
from exp13 import AFTER, PLANS, job, quantities  # noqa: E402
from look10 import fails  # noqa: E402
from run import TRIES  # noqa: E402
from scene import stimuli, unheard  # noqa: E402

SEED = 7
SMALL = replace(PLANS["fresh"], visits=60, turns=12, after=(0, 1, 2, 3, 4, 5, 6), flip=5)


def test_new_rests_are_new_and_every_wiring_has_visits_enough() -> None:
    p = PLANS["fresh"]
    for seed in (*range(6300, 6332), *range(7800, 7832), *range(7900, 7932)):
        pairs, scenes = stimuli(seed, p.drawn, p.alike)
        new = unheard(seed, pairs, scenes)
        assert [c for c, _ in new] == [c for c, _ in pairs[:3]]
        had = [set(x) for x in (*(c for c, _ in new), *(r for _, r in pairs), *scenes)]
        for k, (cue, rest) in enumerate(new):
            assert len(rest) == 3 and not set(rest) & set(cue)
            assert all(len(set(rest) & h) < 2 for h in (*had, *(set(r) for _, r in new[:k])))
        rng = np.random.default_rng([seed, 32])
        where = rng.integers(0, p.scenes, p.visits)
        where[p.turns] = 0
        assert (where[p.turns :] == 0).sum() > max(AFTER)


def test_only_scene_0_gets_the_new_rests_and_loses_them_again() -> None:
    row = live(SEED, "plain", SMALL, SEED, ARMS, Watched)
    assert len(row["pairs"]) == 15 and any(b[1][0] == "N" for b in row["births"])
    never = live(SEED, "plain", replace(SMALL, turns=0, after=()), SEED, ARMS, Watched)
    assert not any(b[1][0] == "N" for b in never["births"])


def test_numbers() -> None:
    PLANS["small"] = SMALL
    try:
        rows = job((SEED, ("plain", "hush"), "small", None))
    finally:
        del PLANS["small"]
    for row in rows:
        q = quantities(row)
        assert all(0 <= q[k] <= 1 for k in q if k.startswith(("new", "back", "others", "stuck")))
        assert 0 <= q["born_new"] <= 3
    assert quantities(rows[0])["quiet_before"] == 0


def test_a_new_rest_that_wins_in_an_unchanged_scene_counts_as_a_failure() -> None:
    rests = [[(0, 1, 2), (3, 4, 5), (6, 7, 8)], [(9, 10, 11), (12, 13, 14), (0, 3, 6)]]
    pairs = [[[15, 14, 13], r] for row in (rests[0], rests[0][1:] + rests[0][:1]) for r in row]
    pairs += [[[15, 14, 13], r] for r in rests[1]]  # two scenes, then the new rests
    hits = np.zeros((2, 3, 16, 1))
    hits[1, 0, list(rests[0][1])] = 5  # scene 1, first cue: the right rest
    row = {"pairs": pairs, "tests": [{"hits": hits.tolist(), "right": [TRIES, TRIES]}]}
    assert not fails(row)[0][0, 0, 0]
    hits[1, 0, list(rests[1][0])] = 9  # and now the new one more
    row["tests"][0]["hits"] = hits.tolist()
    assert fails(row)[0][0, 0, 0]
