"""Hand-run checks: python -m pytest research/scene-or-rule/code/test_change.py"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import change  # noqa: E402
from bend import Bending, Bent  # noqa: E402
from scene import GAP  # noqa: E402  research/rule-reversal/code
from unsaid import Found, Unsaid  # noqa: E402  research/context-in-field/code

SEED = 5


class World:
    def __init__(self, life: Any) -> None:
        self.life = life
        self.pairs, _, self.odd = change.world(SEED, "rule", change.PLANS["change"])
        self.life.run(3000)
        self.rng = np.random.default_rng(SEED)

    def visit(self, scene: int) -> None:
        for i in [*self.rng.permutation(3).tolist(), *self.rng.permutation(3).tolist()]:
            cue, rest = self.pairs[i + 3 * scene]
            self.life.touch(cue, "cue")
            self.life.run(GAP - 2)
            self.life.touch(rest, f"{scene}{i}")
            self.life.run(int(self.rng.integers(900, 1500)))

    def has(self, ear: int) -> set[Any]:
        return {self.life.witness[u][1:] for u, w in self.life.says.items() if w[ear] > 0}

    def three(self, scene: int) -> set[Any]:
        return {(tuple(c), tuple(r)) for c, r in self.pairs[3 * scene : 3 * scene + 3]}


def grown() -> World:
    w = World(Bent(SEED, Bending(), 2_000_000, SEED))
    for s in w.rng.integers(0, 4, 200).tolist():
        w.visit(s)
        if all(any(w.has(e) == w.three(k) for e in w.life.ears) for k in range(4)):
            return w
    pytest.fail("not every scene got a seat")


def test_worlds() -> None:
    plan = change.PLANS["change"]
    got = {k: change.world(SEED, k, plan) for k in change.WORLDS}
    pairs, _, odd = got["rule"]
    assert pairs == got["twin"][0]
    assert [pairs[12 + i] == pairs[i] for i in range(3)] == [i != odd for i in range(3)]
    assert [got["new"][0][12 + i] == pairs[i] for i in range(3)] == [i == odd for i in range(3)]
    assert pairs[12 + odd][1] not in [r for _, r in pairs[:12]]
    assert len({tuple(w[: plan.first]) for _, w, _ in got.values()}) == 1
    assert 0 not in got["rule"][1][plan.first :] and 4 not in got["same"][1]
    assert {0, 4} <= set(got["twin"][1][plan.first :])


def test_a_seat_takes_the_changed_rule_and_only_that() -> None:
    w = grown()
    life = w.life
    ear = next(e for e in life.ears if w.has(e) == w.three(0))
    rest = {e: w.has(e) for e in life.ears if e != ear and e not in life.free}
    for _ in range(12):
        w.visit(4)
        if life.bent:
            break
    assert [(e, life.witness[b][1:]) for _, e, _, b in life.bent] == [
        (ear, (tuple(w.pairs[12 + w.odd][0]), tuple(w.pairs[12 + w.odd][1])))
    ]
    assert w.has(ear) == w.three(4)
    assert {e: w.has(e) for e in rest} == rest
    assert sum(k == ear for _, k, _ in life.strained) >= life.shape.need


def test_what_the_seat_gave_up_is_said_later_and_nothing_else() -> None:
    w = grown()
    life = w.life
    ear = next(e for e in life.ears if w.has(e) == w.three(0))
    for s in [0, 1, 2, 3] * 8:
        w.visit(s)
    asked: list[tuple[int, float]] = []
    real = life.g.lib.sim_delay
    life.g.lib = Proxy(life.g.lib, lambda p, u, d: (asked.append((u, d.value)), real(p, u, d)))
    cue, rest = w.pairs[w.odd]
    life.put_off(ear, tuple(cue), tuple(rest), 7.0)
    ring = next(r for r, e in life.ear_of.items() if e == ear)
    for unit, ms in asked:
        s = life.at[unit]
        assert ring in s.source and ms == float(s.delay[0]) + 7.0
        assert life.shares(s.target, life.row[list(rest)])
    assert asked


class Proxy:
    """The library, but for one call."""

    def __init__(self, lib: Any, delay: Any) -> None:
        self.lib, self.sim_delay = lib, delay

    def __getattr__(self, name: str) -> Any:
        return getattr(self.lib, name)


def test_the_old_rule_coming_again_makes_the_seat_firm() -> None:
    w = grown()
    life = w.life
    ear = next(e for e in life.ears if w.has(e) == w.three(0))
    for _ in range(3):
        w.visit(4)
        w.visit(1)
        w.visit(0)
        w.visit(1)
    assert life.bent == [] and w.has(ear) == w.three(0)
    assert max((n for (_, e), n in life.firm.items() if e == ear), default=0) >= 1


def test_asis_is_the_field_of_context_in_field() -> None:
    """need=0 and speak=0.55 give experiment 12's life there, spike for spike."""
    fired = []
    for life in (Found(SEED, Unsaid(once=True, wear=0.05), 400_000, SEED),
                 Bent(SEED, change.SHAPES["asis"], 400_000, SEED)):  # fmt: skip
        w = World(life)
        for s in w.rng.integers(0, 4, 30).tolist():
            w.visit(s)
        fired.append(([x.fired for x in life.rings.values()], life.taken,
                      [x.fired for x in life.sparks]))  # fmt: skip
    assert fired[0] == fired[1] and fired[0][1]


def test_every_arm_can_be_read() -> None:
    arms = change.PLANS["change"].arms
    change.PLANS["tiny"] = change.Plan(10, 10, arms)
    try:
        rows = change.job((SEED, arms, "tiny"))
    finally:
        del change.PLANS["tiny"]
    for row in rows:
        q = change.quantities(row)
        assert q["right"] in (0.0, 1.0) and len(row["seats"]) == 2
