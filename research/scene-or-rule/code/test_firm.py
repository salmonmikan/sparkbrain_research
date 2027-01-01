"""Hand-run checks: python -m pytest research/scene-or-rule/code/test_firm.py"""

from __future__ import annotations

import sys
from dataclasses import asdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import outgrow  # noqa: E402
from outgrow import WAYS  # noqa: E402
from test_change import World  # noqa: E402
from twice import Twice  # noqa: E402

SEED = 5


def test_firm_is_twice_with_a_stronger_hush() -> None:
    a, b = asdict(WAYS["twice"]), asdict(WAYS["firm"])
    assert {k for k in a if a[k] != b[k]} == {"hush"} and b["hush"] == 4 * a["hush"]


def test_the_stronger_hush_reaches_the_field() -> None:
    asked: list[float] = []
    life = Twice(SEED, WAYS["firm"], 200_000, SEED)
    real = life.g.lib

    class Heard:
        def __getattr__(self, name: str) -> object:
            if name != "sim_hush":
                return getattr(real, name)
            return lambda p, u, to, much, ms: (
                asked.append(much.value),
                real.sim_hush(p, u, to, much, ms),
            )[1]

    life.g.lib = Heard()
    w = World(life)
    for s in (0, 1, 2, 0):
        w.visit(s)
    assert life.sparks and set(asked) == {2.0 * life.birth.threshold}


def test_firm_can_be_read() -> None:
    outgrow.PLANS["tiny"] = outgrow.Away(8, 4, 8, 2, ("firm",), 5, 6, odd=0.1)
    try:
        q = outgrow.quantities(outgrow.job((SEED, "firm", "tiny")))
        assert {"grew", "unseated", "first", "soon", "away_seat"} <= set(q)
    finally:
        del outgrow.PLANS["tiny"]
