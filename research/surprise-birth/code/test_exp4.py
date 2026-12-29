"""Hand-run checks: python -m pytest research/surprise-birth/code/test_exp4.py"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

sys.path[:0] = [str(Path(__file__).resolve().parent)]

import exp3  # noqa: E402
import exp4  # noqa: E402
from life import recall  # noqa: E402
from long import through  # noqa: E402
from reuse import Reusing  # noqa: E402
from run import RULES  # noqa: E402


def life_of(name: str, watch: Any = None) -> Any:
    birth, reuse = exp3.ARMS[name]
    make = lambda seed, birth, *rest: Reusing(seed, birth, reuse, *rest)  # noqa: E731
    return through(77, birth, RULES["slow"], 41, 3, make, watch)


@pytest.mark.parametrize("name", exp4.FORMS)
def test_asking_on_the_way_leaves_the_life_alone(name: str) -> None:
    def ask(k: int, life: Any, old: Any, new: Any) -> None:
        recall(life.g, [p[0] for p in old], 2, 5)

    (a, old, _), (b, _, _) = life_of(name), life_of(name, ask)
    assert a.rate == b.rate and a.alive == b.alive
    assert [(s.t, s.died, s.fired) for s in a.sparks] == [(s.t, s.died, s.fired) for s in b.sparks]
    assert np.array_equal(a.g.state()["w"], b.g.state()["w"])

    # a copy of a copy answers like the life itself, until something in it is silenced
    cues = [p[0] for p in old]
    copy = a.g.frozen(0, 1)
    assert np.array_equal(recall(a.g, cues, 3, 9), recall(copy, cues, 3, 9))
    rest = exp4.leftovers(a, old)
    stay = [a.at[u] for u in a.at if u not in rest]
    assert sorted(s.label for s in stay) == ["old0", "old1", "old2"]
    for unit in a.at:
        copy.death(unit)
    before = a.g.state()["w"]
    assert recall(copy, cues, 3, 9).sum() < recall(a.g, cues, 3, 9).sum()
    assert np.array_equal(before, a.g.state()["w"])  # silencing is in the copy only


def test_it_is_the_life_of_experiment_3() -> None:
    old = {r["arm"]: r for r in exp3.pairs((3000, ("reuse", "own"), "slow", 41, 4))}
    new = {r["arm"]: r for r in exp4.hour((3000, ("reuse", "own"), 41, 4))}
    for name, r in new.items():
        assert r["old"] == old[name]["old"] and r["last"] == old[name]["last"]
        assert r["births"] == len(old[name]["births"])
