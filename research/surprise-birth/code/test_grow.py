"""Hand-run checks: python -m pytest research/surprise-birth/code/test_grow.py"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

sys.path[:0] = [str(Path(__file__).resolve().parent)]

from exp2 import OWN  # noqa: E402
from grow import Growing  # noqa: E402
from life import Birth, Life  # noqa: E402
from reuse import Reuse, Reusing  # noqa: E402

from sparkbrain.runtime import LiveField, UsePlasticity, UseRule, poke, stroke  # noqa: E402

MECHS = {
    "off": None,
    "use": UseRule(idle=1.0),
    "slow": UseRule(idle=0.03, forget=0.25),
}


@pytest.mark.skipif(sys.version_info < (3, 12), reason="sum() of floats differs before 3.12")
@pytest.mark.parametrize("name", MECHS)
@pytest.mark.parametrize("topology", [41, 7])
def test_without_births_it_is_spike_for_spike_the_runtime(name: str, topology: int) -> None:
    rule = MECHS[name]
    mechanisms = [] if rule is None else [UsePlasticity(rule)]
    live = LiveField(noise_seed=77, topology_seed=topology, mechanisms=mechanisms)
    fast = Growing(77, 4000, rule, topology_seed=topology)
    for schedule, ms in ((None, 1000), (stroke("forward"), 700), (poke((6, 7, 8)), 2300)):
        if schedule is not None:
            live.inject(schedule)
            fast.inject(schedule)
        slow = [(t, u) for _ in range(ms) for t, u in live.step()]
        t, u, _ = fast.run(ms)
        assert slow
        assert list(zip(t.tolist(), u.tolist(), strict=True)) == slow
    state = fast.state()
    for i, e in enumerate(live.field.connections.values()):
        assert e.weight == state["w"][i]


def test_a_frozen_copy_runs_on_its_own_clock_and_leaves_the_life_alone() -> None:
    rule = UseRule(idle=0.03, forget=0.25)
    one, two = Growing(5, 2000, rule), Growing(5, 2000, rule)
    one.run(1000)
    two.run(1000)
    twin = one.frozen(9, 300)
    before = twin.state()["w"].copy()
    twin.run(100)
    twin.inject(poke((1, 2, 3)))
    t, u, _ = twin.run(200)
    assert {one.receptors[r] for r in (1, 2, 3)} <= {
        int(x) for x, at in zip(u, t, strict=True) if 100 <= at < 101
    }
    assert np.array_equal(twin.state()["w"], before)
    for a, b in zip(one.run(1000), two.run(1000), strict=True):
        assert np.array_equal(a, b)


def test_a_born_unit_fires_on_its_inputs_together_and_fires_its_target_later() -> None:
    from sparkbrain.runtime import FieldPhysics

    g = Growing(1, 2000, None, FieldPhysics(noise_rate_hz=0.0, exc_gain=0.0, inhibition=0.0))
    row = g.receptors
    unit = g.birth((row[:3], [0.41] * 3, [3.0] * 3), ([row[9]], [1.2], [20.0]),
                   threshold=0.8, homeo=False, apart=True)  # fmt: skip
    assert unit == 128
    g.inject(poke((0, 1, 2)))
    t, u, _ = g.run(50)
    assert {int(a): float(b) for a, b in zip(u, t, strict=True)} == {
        row[0]: 0.0, row[1]: 0.0, row[2]: 0.0, unit: 3.0, row[9]: 23.0}  # fmt: skip
    g.run(850)
    g.inject(poke((0, 1)))
    assert unit in g.run(50)[1]  # two of the three just reach the threshold
    g.death(unit)
    g.inject(poke((0, 1, 2)))
    assert set(g.run(50)[1].tolist()) == {row[0], row[1], row[2]}


def _pair(life: Life, label: str) -> None:
    life.touch((1, 2, 3), label + ":cue")
    life.run(22)
    life.touch((9, 11, 13), label)
    life.run(1500)


def test_one_pair_gets_one_unit_and_being_right_keeps_it() -> None:
    life = Life(3, Birth(), UseRule(idle=0.03, forget=0.25), 60_000)
    life.run(2000)
    for _ in range(20):
        _pair(life, "a")
    assert [s.label for s in life.sparks].count("a") == 1
    spark = next(s for s in life.sparks if s.label == "a")
    state = life.g.state()
    kept = state["w"][state["src"] == spark.unit].max()
    assert spark.died is None and kept > 0.8 * life.birth.push


def test_a_unit_whose_announcement_never_comes_true_goes() -> None:
    life = Life(3, Birth(), UseRule(idle=0.03, forget=1.0), 80_000)
    life.run(2000)
    _pair(life, "a")
    assert len(life.at) == 1
    life.run(75_000)
    assert not life.at and life.sparks[0].died


def test_what_was_on_its_way_to_a_dead_unit_does_not_reach_the_next_one_in_its_place() -> None:
    from sparkbrain.runtime import FieldPhysics

    g = Growing(1, 2000, None, FieldPhysics(noise_rate_hz=0.0, exc_gain=0.0, inhibition=0.0))
    row = g.receptors
    unit = g.birth((row[:3], [0.41] * 3, [20.0] * 3), ([row[9]], [1.2], [20.0]),
                   threshold=0.8, homeo=False, apart=True)  # fmt: skip
    g.inject(poke((0, 1, 2)))
    g.run(2)
    g.death(unit)
    again = g.birth(([row[5]], [0.1], [3.0]), ([row[9]], [1.2], [20.0]),
                    threshold=0.8, homeo=False, apart=True)  # fmt: skip
    assert again == unit
    assert unit not in g.run(60)[1]


def test_a_blind_draw_gives_as_many_births_in_each_phase() -> None:
    from run import born_in, job

    rows = {r["arm"]: r for r in job((1000, ("surprise", "picked"), "slow", 41))}
    assert born_in(rows["picked"]) == born_in(rows["surprise"])


def test_a_unit_that_needs_all_its_inputs_together_stays_silent_on_two_or_apart() -> None:
    from sparkbrain.runtime import FieldPhysics

    g = Growing(1, 3000, None, FieldPhysics(noise_rate_hz=0.0, exc_gain=0.0, inhibition=0.0))
    row = g.receptors
    each = 1.4 * 0.8 / 3
    unit = g.birth((row[:3], [each] * 3, [3.0] * 3), ([row[9]], [1.2], [20.0]),
                   threshold=0.8, homeo=False, apart=True, fade=4.0)  # fmt: skip
    g.inject(poke((0, 1, 2)))
    assert unit in g.run(500)[1]
    g.inject(poke((0, 1)))
    assert unit not in g.run(500)[1]
    g.inject([(0, 0, 1.2), (6, 1, 1.2), (12, 2, 1.2)])
    assert unit not in g.run(500)[1]


def test_what_counts_as_the_same_pair() -> None:
    from dataclasses import replace

    own, most = Life(3, replace(Birth(), same="all"), None, 10), Life(3, Birth(), None, 10)
    three = np.array([1, 2, 3])
    assert most.shares(three, [1, 2, 4]) and not own.shares(three, [1, 2, 4])
    assert own.shares(three, [1, 2, 3]) and own.shares(three, [1, 2])  # one did not fire


def test_a_blind_half_hour_has_as_many_births_in_every_five_minutes() -> None:
    from exp2 import ARMS, BLOCK_MS, blind
    from long import through
    from run import RULE

    model, *_ = through(2, ARMS["own"], RULE, minutes=6)
    other, *_ = through(2, blind(2, model), RULE, minutes=6)
    assert len(model.sparks) == len(other.sparks) > 5
    a, b = (np.bincount([s.t // BLOCK_MS for s in x.sparks], minlength=2) for x in (model, other))
    assert np.abs(a - b).max() <= 1  # a pick at the very end can be made up in the next five


def _taught(seed: int, end: int) -> dict[int, tuple[int, ...]]:
    """Pairs that come, change and end, by the time of each touch."""
    from life import GAP

    rng = np.random.default_rng(seed)
    places = [tuple(sorted(rng.choice(16, 3, replace=False).tolist())) for _ in range(16)]
    touches: dict[int, tuple[int, ...]] = {}
    for i, t in enumerate(range(1000, end, 400)):
        k = i if i < 4 else 4 + int(rng.integers(4))  # four pairs come only once
        touches[t], touches[t + GAP] = places[2 * k], places[2 * k + 1]
    return touches


def _side_by_side(life: Life, birth: Any, live: LiveField, ms: int,
                  touches: dict[int, tuple[int, ...]], current: float) -> None:  # fmt: skip
    """The same Sparks at the same times, and every spike of the field and of the Sparks."""
    spikes: tuple[list, list] = [], []
    fired: list[tuple[float, int]] = []
    seen: dict[int, Any] = {}

    def step() -> None:
        spikes[0].extend(live.step())
        fired.extend(birth.fired)
        seen.update({s.number: s for s in birth.sparks})

    keep = life.g.run

    def run(n: int) -> Any:  # what Life sees, kept
        t, u, own = keep(n)
        spikes[1].extend(zip(t[u < 128].tolist(), u[u < 128].tolist(), strict=True))
        return t, u, own

    life.g.run = run  # type: ignore[method-assign]
    while live.t < ms:
        now = int(live.t)
        if now in touches:
            live.inject([(0.0, r, current) for r in touches[now]])
            life.touch(touches[now], "")
            step()
            step()
        else:
            life.run(1)
            step()
    assert spikes[0] == spikes[1]
    assert [(s.born_ms, s.source, s.target, s.lag) for s in seen.values()] == [
        (s.t, s.source.tolist(), s.target.tolist(), s.delay[0]) for s in life.sparks
    ]
    theirs = [(t, n + 1) for n, s in enumerate(life.sparks) for t in s.fired]
    assert sorted(fired) == sorted(theirs)
    assert len(theirs) > 50
    living = [n + 1 for n, s in enumerate(life.sparks) if s.died is None]
    assert [s.number for s in birth.sparks] == living
    assert len(living) > 0
    state = life.g.state()
    for s, theirs_ in zip(birth.sparks, [life.sparks[n - 1] for n in living], strict=True):
        mine = state["src"] == theirs_.unit
        for ours, what in ((s.weight, "w"), (s.use, "use")):
            assert dict(zip(s.target, ours, strict=True)) == dict(
                zip(state["dst"][mine].tolist(), state[what][mine].tolist(), strict=True)
            )


@pytest.mark.skipif(sys.version_info < (3, 12), reason="sum() of floats differs before 3.12")
@pytest.mark.parametrize(("seed", "topology"), [(3, 41), (4, 7), (5, 41)])
def test_the_runtime_switch_does_what_the_experiment_did(seed: int, topology: int) -> None:
    """``SurpriseBirth`` against the life of exp2 ("own")."""
    from exp2 import OWN
    from life import CURRENT

    from sparkbrain.runtime import SurpriseBirth

    ms, rule = 56_000, MECHS["slow"]
    life = Life(seed, OWN, rule, ms + 10, topology=topology)
    birth = SurpriseBirth(birth="surprise")
    live = LiveField(
        noise_seed=seed, topology_seed=topology, mechanisms=[UsePlasticity(rule), birth]
    )
    _side_by_side(life, birth, live, ms, _taught(seed, 40_000), CURRENT)
    assert birth.born > len(birth.sparks)  # some are gone


@pytest.mark.skipif(sys.version_info < (3, 12), reason="sum() of floats differs before 3.12")
@pytest.mark.parametrize(
    ("seed", "topology", "what"),
    [(3, 41, "pairs"), (4, 7, "pairs"), (5, 41, "strokes"), (6, 7, "strokes"), (7, 41, "both")],
)
def test_reuse_in_the_runtime_does_what_the_experiment_did(
    seed: int, topology: int, what: str, monkeypatch: Any
) -> None:
    """``SurpriseBirth(reuse="on")`` against the lives of exp3 and exp4 ("reuse"), with pairs
    and with weak strokes in both directions, where other places fire every time."""
    from sparkbrain.runtime import SurpriseBirth

    current = 3.0 if what == "pairs" else 1.2
    monkeypatch.setattr("life.CURRENT", current)
    ms, rule = 56_000, MECHS["slow"]
    life = Reusing(seed, OWN, Reuse(), rule, ms + 10, topology=topology)
    birth = SurpriseBirth(birth="surprise", reuse="on")
    live = LiveField(
        noise_seed=seed, topology_seed=topology, mechanisms=[UsePlasticity(rule), birth]
    )
    touches = _taught(seed, 40_000) if what != "strokes" else {}
    if what != "pairs":
        for n, t in enumerate(range(1200, 40_000, 800)):
            order = range(16) if n % 3 else range(15, -1, -1)
            touches |= {t + 6 * i: (r,) for i, r in enumerate(order)}
    _side_by_side(life, birth, live, ms, touches, current)
    comings = [sum(s.cue.sizes) for s in birth.sparks]
    assert max(comings) > 10
    for s in birth.sparks:
        its = life.cues[life.sparks[s.number - 1].unit]
        assert (tuple(s.cue.before), tuple(s.cue.now)) == its.key
        assert sum(s.cue.sizes) == len(its.sizes)
        assert {u: (n, x) for u, n, x in s.cue.count} == {
            u: (its.count[u], its.lead[u]) for u in its.count
        }


RULE = UseRule(idle=0.03, forget=0.25)


def test_with_both_switches_off_a_reusing_life_is_the_old_life() -> None:
    one = Life(3, OWN, RULE, 30_000)
    two = Reusing(3, OWN, Reuse(adopt=False, one=False), RULE, 30_000)
    for life in (one, two):
        life.run(500)
        for k in range(8):
            _pair(life, str(k))
            for i in range(16):  # and something that is a little different every time
                life.touch((i,), "stroke")
                life.run(4)
            life.run(900)
    assert one.touches == two.touches and one.rate == two.rate
    assert [(s.t, s.fired) for s in one.sparks] == [(s.t, s.fired) for s in two.sparks]


def test_a_stroke_gets_one_unit_for_each_place_however_often_it_comes(monkeypatch: Any) -> None:
    monkeypatch.setattr("life.CURRENT", 1.2)  # weak: other places fire every time
    born = {}
    for on in (True, False):
        life = Reusing(4, OWN, Reuse(adopt=on, one=on), RULE, 60_000)
        life.run(500)
        for _ in range(40):
            for i in range(16):
                life.touch((i,), "stroke")
                life.run(4)
            life.run(1000)
        born[on] = len(life.sparks)
        if on:
            keys = [life.cues[u].key for u in life.at]
            assert len(set(keys)) == len(keys)
            for spark in life.at.values():  # it listens to its own cue and nothing else
                assert set(spark.source.tolist()) <= set(life.cues[spark.unit].key[0])
    assert born[True] <= 14 < born[False]


def test_rewired_it_answers_to_the_new_places_and_keeps_its_life() -> None:
    g = Growing(1, 3000, None)
    g.run(1000)
    a, b = np.array(g.receptors[:3]), np.array(g.receptors[8:11])
    out = (np.array(g.receptors[12:15]), np.full(3, 3.0), np.full(3, 15.0))
    unit = g.birth((a, np.full(3, 0.5), np.full(3, 3.0)), out,
                   threshold=1.0, homeo=False, apart=True, fade=4.0)  # fmt: skip
    g.hit(unit, out[0])
    had = g.state()
    g.rewire(unit, (b, np.full(3, 0.5), np.full(3, 3.0)), 9.0)
    now = g.state()
    assert sorted(now["src"][now["dst"] == unit]) == sorted(b)
    for k in ("w", "use"):
        assert np.array_equal(now[k][now["src"] == unit], had[k][had["src"] == unit])
    said = {}
    for first in (0, 8):  # the old places, then the new ones; the field's inhibition can stop it
        for noise in range(10):
            twin = g.frozen(noise, 300)
            twin.run(200)
            twin.inject([(0.0, first + i, 3.0) for i in range(3)])
            t, u, _ = twin.run(20)
            late = [np.abs(t[u == x] - 212.0).min(initial=99.0) < 1.0 for x in out[0]]
            said.setdefault(first, []).append((bool((t[u == unit] < 206.0).any()), all(late)))
    assert not any(fired for fired, _ in said[0])
    assert sum(fired for fired, _ in said[8]) >= 3
    # 3 ms to the unit and, from now on, 9 ms from it to what it says
    assert sum(fired and late for fired, late in said[8]) >= 2


def test_only_one_unit_is_kept_by_what_came() -> None:
    use = {}
    for one in (True, False):
        life = Reusing(5, OWN, Reuse(adopt=False, one=one), RULE, 20_000)
        life.run(500)
        both = ((1, 2, 3), (4, 5, 6))
        lives = ((both[0], (9, 10, 11)), (both[1], (9, 10, 12)))
        for cue, rest in (*lives, (both[0] + both[1], (9, 10, 11))):  # then both announce
            life.touch(cue, "cue")
            life.run(22)
            life.touch(rest, "rest")
            life.run(1000)
        s = life.g.state()
        use[one] = [s["use"][s["src"] == x.unit].max() for x in life.sparks]
        assert len(use[one]) == 2
    assert use[True][0] > 0.5 and use[True][1] == 0.0  # the first said all of it
    assert min(use[False]) > 0.5


def test_only_one_unit_is_kept_when_a_birth_is_refused() -> None:
    use = {}
    for one in (True, False):
        life = Reusing(5, OWN, Reuse(one=one), RULE, 20_000)
        life.run(500)
        rest = (9, 10, 11)
        for cue in ((1, 2, 3), (4, 5, 6)):
            life.touch(cue, "cue")
            life.run(22)
            life.touch(rest, "rest")
            life.run(1000)
        assert len(life.sparks) == 2
        for spark in life.at.values():  # neither says anything, so what comes is a surprise
            spark.fired.clear()
        life.announced = lambda units: np.zeros(len(units), bool)  # type: ignore[method-assign]
        life.touch((1, 2, 3, 4, 5, 6), "cue")
        life.run(22)
        assert not life.touch(rest, "rest")["born"]
        s = life.g.state()
        use[one] = [float(s["use"][s["src"] == x.unit].max()) for x in life.sparks]
    assert use[True][0] > 0.0 and use[True][1] == 0.0  # both are right: the older
    assert min(use[False]) > 0.0
