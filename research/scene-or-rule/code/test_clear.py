"""Hand-run checks: python -m pytest research/scene-or-rule/code/test_clear.py"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import outgrow  # noqa: E402
from clear import Clear, Clearing, beating  # noqa: E402
from steady import Steady  # noqa: E402
from test_change import World  # noqa: E402

SEED = 5
SPIKES = """
import sys, hashlib
sys.path.insert(0, {here!r})
from test_change import World
from steady import Steady, Steadying
{more}
w = World(Steady(5, Steadying(), 200_000, 5))
for s in (0, 1, 2, 0, 3, 1):
    w.visit(s)
g = w.life.g.state()
print(len(w.life.sparks), hashlib.sha256(g["w"].tobytes()).hexdigest())
"""


def grown(shape: Clearing) -> World:
    w = World(Clear(SEED, shape, 2_000_000, SEED))
    for s in w.rng.integers(0, 4, 200).tolist():
        w.visit(s)
        if all(any(w.has(e) == w.three(k) for e in w.life.ears) for k in range(4)):
            return w
    raise AssertionError("not every scene got a seat")


def test_the_changed_library_does_nothing_until_it_is_asked_to() -> None:
    got = [
        subprocess.run([sys.executable, "-c", SPIKES.format(here=str(HERE), more=more)],
                       capture_output=True, text=True, check=True).stdout
        for more in ("", "import clear")
    ]  # fmt: skip
    assert got[0] == got[1] != ""


def test_a_step_to_another_scene_does_not_count_against_a_seat() -> None:
    w = grown(Clearing())
    n = len(w.life.strained)
    for s in w.rng.integers(0, 4, 40).tolist():
        w.visit(s)
    late = len(w.life.strained) - n
    w = grown(Clearing(after=0))
    n = len(w.life.strained)
    for s in w.rng.integers(0, 4, 40).tolist():
        w.visit(s)
    assert late < len(w.life.strained) - n


def test_a_seat_takes_the_changed_rule_and_only_that() -> None:
    w = grown(Clearing())
    life = w.life
    ear = next(e for e in life.ears if w.has(e) == w.three(0))
    rest = {e: w.has(e) for e in life.ears if e != ear and e not in life.free}
    for _ in range(16):
        w.visit(4)
        if life.bent:
            break
    assert [e for _, e, *_ in life.bent] == [ear] and w.has(ear) == w.three(4)
    assert {e: w.has(e) for e in rest} == rest


def test_what_a_seat_stands_for_moves_by_a_bend_alone() -> None:
    w = grown(Clearing())
    life = w.life
    was = {(u, e): x for u, says in life.says.items() for e, x in says.items()}
    n, known = len(life.bent), set(life.witness)
    for s in w.rng.integers(0, 4, 20).tolist():
        w.visit(s)
    assert len(life.bent) == n and set(life.witness) == known
    assert {(u, e): x for u, says in life.says.items() for e, x in says.items()} == was


def test_a_ring_whose_beat_is_late_goes_and_one_that_stopped_does_not() -> None:
    life = Clear(SEED, Clearing(), 200_000, SEED)
    life.run(1000)
    one, two = list(life.rings)[:2]
    t = life.g.t
    life.rings[one].fired.append(t - 30.0)
    assert Steady.going(life) == [] and life.going() == [one] == beating(life)
    life.rings[two].fired.append(t - 25.0)  # the later one stopped the other
    assert life.going() == [two]
    life.run(30)
    assert life.going() == []


def test_a_spark_holds_back_every_place_it_does_not_speak_to() -> None:
    asked: list[tuple[int, int, float]] = []
    life = Clear(SEED, Clearing(), 200_000, SEED)
    real = life.g.lib

    class Heard:
        def __getattr__(self, name: str) -> object:
            if name != "sim_hush":
                return getattr(real, name)
            return lambda p, u, to, much, ms: (
                asked.append((u, to, much.value)),
                real.sim_hush(p, u, to, much, ms),
            )[1]

    life.g.lib = Heard()
    w = World(life)
    for s in (0, 1, 2, 0):
        w.visit(s)
    assert life.sparks and asked
    for x in life.sparks:
        mine = {to for u, to, _ in asked if u == x.unit}
        assert mine == set(life.row.tolist()) - set(x.target.tolist())
    assert {much for *_, much in asked} == {0.5 * life.birth.threshold}


def test_ears_hold_each_other_back_only_where_it_is_asked_for() -> None:
    """``hush`` is also context-in-field's name for what an ear does to the others: as experiments 5
    to 10 were run, ears urged each other on. ``among`` says it by a name of its own."""
    for name, much in (("firm", 2.0), ("firm11", -6.0), ("twice", 0.5), ("twice11", -6.0)):
        life = outgrow.Twice(3, outgrow.WAYS[name], 5000, 3)
        g, ears = life.g.state(), np.array(list(life.ears))
        other = np.isin(g["src"], ears) & np.isin(g["dst"], ears) & (g["src"] != g["dst"])
        assert other.sum() == len(ears) * (len(ears) - 1)
        assert np.allclose(g["w"][other], much * life.birth.threshold)


def test_clear_can_be_read() -> None:
    outgrow.PLANS["tiny"] = outgrow.Away(8, 4, 8, 2, ("clear",), 5, 6, odd=0.1)
    try:
        for arm in ("clear", "plain"):
            q = outgrow.quantities(outgrow.job((SEED, arm, "tiny")))
            assert {"grew", "many", "first", "away_lives"} <= set(q)
            assert all(np.isfinite(x) for x in q.values())
    finally:
        del outgrow.PLANS["tiny"]
