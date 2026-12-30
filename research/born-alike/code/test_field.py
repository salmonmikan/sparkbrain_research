"""With the new parts off, field.c fires like fast.c, which fires like the runtime."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent


def _own(name: str) -> Any:
    """Other themes have modules of the same names: take the ones of this folder."""
    for other in ("field", "alike", "exp1", "exp2", "exp3", "exp4", "exp5", "exp6"):
        old = sys.modules.get(other)
        if old is not None and Path(str(old.__file__)).parent != HERE:
            del sys.modules[other]
    sys.path.insert(0, str(HERE))
    try:
        if name in sys.modules:
            return sys.modules[name]
        spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(str(HERE))


field = _own("field")
alike = _own("alike")
exp2 = _own("exp2")
exp3 = _own("exp3")
exp4 = _own("exp4")
exp5 = _own("exp5")
exp6 = _own("exp6")
sys.path.insert(0, str(HERE.parents[1] / "use-dependent-forgetting" / "code"))

from fast import FastLive  # noqa: E402
from rule import UsePlasticity, UseRule  # noqa: E402

from sparkbrain.runtime import FieldPhysics, poke  # noqa: E402

LEFT = (1, 2, 3, 4, 5)


def test_same_as_fast() -> None:
    names = ("eta", "window_ms", "cap", "tau_ms", "hold", "use_tau_ms", "idle",
             "input_tail_ms", "idle_use", "refill_ms", "refill_hz")  # fmt: skip
    for wire in (False, True):
        rule = UseRule(**dict(zip(names, field.WIRE, strict=True)))
        a = FastLive(FieldPhysics(exc_gain=3.0), 5000, UsePlasticity(rule) if wire else None,
                     10_000, 41)  # fmt: skip
        b = field.Field(field.net(41), 5000, 10_000, field.Rule(wire=wire))
        for _ in range(10):
            a.inject(poke(LEFT))
            b.poke(LEFT)
            ta = a.run(1000)
            b.run(1000)
            assert np.array_equal(ta, b.trace)
        assert np.array_equal(a._get()[0], b.state().w[a.pick])
        assert np.array_equal(a._get()[3], b.state().base)


def test_born_alike() -> None:
    w = alike.wiring(41)
    assert len(w.born) == alike.KINDS
    assert len(set(w.base[w.born])) == 1
    for u in w.born:
        assert (w.dst == u).sum() == 12 and (w.src == u).sum() == 6
        assert not set(w.src[w.dst == u]) & set(w.dst[w.src == u])
    into = [*w.src[w.dst >= w.n_grid], *w.dst[w.src >= w.n_grid]]
    assert max(into) < w.n_grid  # no Spark reaches another directly
    learned = set(w.in_idx.tolist())
    assert not learned & set(np.nonzero(w.src >= w.n_grid)[0].tolist())


def test_side_follows_order() -> None:
    """The grid fires after the Spark: up. Before it: down. The other property stays put."""
    w = alike.wiring(41)
    u = int(w.born[0])
    targets = w.dst[w.src == u]
    for first, up in ((True, True), (False, False)):
        f = field.Field(w, 1, 1000, field.Rule(wire=False, threshold=False, side=True))
        s = f.state()
        s.side[w.born] = 0.0
        f.load(s)
        f.poke(())  # opens the time in which an input counts
        for step in (first, not first):
            for v in ([u] if step else targets):
                f.kick(int(v))
            f.run(6)
        after = f.state()
        assert (after.side[u] > 0) == up and after.side[u] != 0
        assert np.array_equal(after.tau, s.tau) and np.array_equal(after.w, s.w)


def test_only_partners_it_has_move_the_side() -> None:
    """A partner a Spark only could have (weight 0) leaves its side alone; once taken, it counts."""
    w = alike.wiring(41, True, exp6.REACH)
    u = int(w.born[0])
    e = np.nonzero((w.src == u) & (w.w == 0))[0][:20]
    for taken in (False, True):
        for first, up in ((True, True), (False, False)):
            f = field.Field(w, 1, 1000, field.Rule(wire=False, threshold=False, side=True))
            s = f.state()
            s.side[w.born] = 0.0
            s.w[w.src == u] = 0.0
            s.w[e] = float(taken)
            f.load(s)
            f.poke(())  # opens the time in which an input counts
            for step in (first, not first):
                for v in [u] if step else w.dst[e]:
                    f.kick(int(v))
                f.run(6)
            side = f.state().side[u]
            assert (side != 0 and (side > 0) == up) if taken else side == 0


def test_side_zero_reaches_nobody() -> None:
    w = alike.wiring(41)
    runs = []
    for mute in (False, True):
        f = field.Field(w, 3, 2000, field.Rule())
        s = f.state()
        s.side[w.born] = 0.0
        f.load(s)
        f.mute(w.born if mute else ())
        f.poke(LEFT)
        runs.append(f.run(2000)[: w.n_grid])
    assert np.array_equal(*runs)


def test_lives_and_lab() -> None:
    w = alike.wiring(41)
    a = alike.live(w, 1, "X", field.Rule(side=True), 0.0)
    b = alike.live(w, 1, "X", field.Rule(side=True), 0.0)
    assert np.array_equal(a["path"], b["path"]) and not a["path"][0].any()
    assert (a["state"].side[w.born] != 0).all() and (a["state"].side[: w.n_grid] == 1).all()
    x = alike.answers(w, a["state"], (1, 2))
    assert x.shape == (2, 5, 12, w.n)
    assert alike.moved(x, x, alike.GRID)[0] == 0.0


def test_each_touch_is_measured_on_its_own() -> None:
    w = alike.wiring(41)
    s = alike.live(w, 1, "X", field.Rule(side=True), 0.0)["state"]
    both = alike.work(w, s, (1, 2))
    left, right = (alike.work(w, s, (1, 2), (place,)) for place in (alike.LEFT, alike.RIGHT))
    assert np.allclose(both, (left + right) / 2)
    assert np.abs(right[:, 1]).any() and not np.allclose(left[:, 1], right[:, 1])


def test_hold_times_follow_experience_and_can_be_dealt_out() -> None:
    w = alike.wiring(41, fixed_in=True)
    inputs = np.isin(w.dst, w.born)
    a = alike.live(w, 1, "X", exp2.OWN, 0.0)
    tau = a["state"].tau
    assert (a["hold_path"][0] == 18).all() and tau[w.born].std() > 1
    assert (tau[: w.n_grid] == 18).all()
    assert np.array_equal(a["state"].w[inputs], w.w[inputs])
    b = alike.live(w, 1, "X", exp2.FIXED, 0.0, holds=a["hold_path"][:, ::-1])
    assert np.array_equal(b["hold_path"], a["hold_path"][:, ::-1])


def test_swapping_hold_times_changes_nothing_else() -> None:
    w = alike.wiring(41, fixed_in=True)
    s = alike.live(w, 1, "X", exp2.OWN, 0.0)["state"]
    t = exp2.changed(s, w.born, "swapped", np.random.default_rng(1))
    assert np.array_equal(np.sort(t.tau), np.sort(s.tau)) and not np.array_equal(t.tau, s.tau)
    assert np.array_equal(t.w, s.w) and np.array_equal(t.side, s.side)
    x = alike.answers(w, s, (1, 2))
    assert exp2.roles(x, w.born).shape == (2, 48)


def test_chosen_partners_stay_as_many_and_as_strong() -> None:
    w = alike.wiring(41, True, exp3.REACH)
    born = exp3.inputs(w, w.w)
    assert ((born > 0).sum(1) == 12).all()
    assert np.array_equal(born, exp3.inputs(alike.wiring(41, True), alike.wiring(41, True).w))
    ends = {}
    for arm in ("own", "lot"):
        a = alike.live(w, 1, "apart", exp2.FIXED, 0.0, choice=exp3.CHOICES[arm], lot=[1])
        ends[arm] = exp3.inputs(w, a["state"].w)
        assert np.allclose(np.sort(ends[arm]), np.sort(born))  # as many, as strong
        assert ((ends[arm] > 0) & (born > 0)).sum(1).max() < 12  # but others
    assert not np.array_equal(ends["own"], ends["lot"])


def test_trading_inputs_moves_nothing_else() -> None:
    w = alike.wiring(41, True, exp3.REACH)
    s = alike.live(w, 1, "apart", exp2.FIXED, 0.0, choice=exp3.OWN, lot=[1])["state"]
    chosen = exp3.inputs(w, s.w)
    assert np.array_equal(exp3.listening(w, s, chosen).w, s.w)
    t = exp3.listening(w, s, chosen[::-1])
    assert np.allclose(exp3.inputs(w, t.w), chosen[::-1])
    others = ~np.isin(w.dst, w.born)
    assert np.array_equal(t.w[others], s.w[others]) and np.array_equal(t.side, s.side)


def test_both_worlds_touch_each_place_as_often(monkeypatch: pytest.MonkeyPatch) -> None:
    w, places = alike.wiring(41, fixed_in=True), []
    monkeypatch.setattr(alike.Field, "poke", lambda _, place, **how: places.append(tuple(place)))
    touched = []
    for world in alike.MEETINGS:
        places.clear()
        alike.live(w, 1, world, exp2.FIXED, 0.0)
        touched.append(np.bincount([u for p in places for u in p]).tolist())
    assert touched[0] == touched[1] and len(places) == 120


def test_preference_is_a_share() -> None:
    x, born = np.zeros((2, 5, 12, 176)), np.arange(128, 176)
    x[:, 1, 0, 128], x[:, 3, 0, 129] = 9, 9
    p, fired = exp3.prefers(x, born)
    assert p[0] == -0.9 and p[1] == 0.9 and not p[2:].any() and fired[0] == 9


def test_a_full_unit_takes_no_new_listener() -> None:
    w = alike.wiring(41, True, exp3.REACH)
    at_birth = (exp3.inputs(w, w.w) > 0).sum(0)
    heard = {}
    for name, choice in (("free", exp3.OWN), ("room", exp4.ROOM)):
        ends = exp3.inputs(w, alike.live(w, 1, "apart", exp2.FIXED, 0.0, choice=choice,
                                         lot=[1])["state"].w)  # fmt: skip
        assert ((ends > 0).sum(1) == 12).all()
        heard[name] = (ends > 0).sum(0)
    assert (heard["room"] <= np.maximum(at_birth, 8)).all()
    assert (heard["free"] > np.maximum(at_birth, 8)).any()


def test_the_smaller_side_is_counted_per_life() -> None:
    p = np.zeros((2, 48))
    p[0, :6], p[0, 6:20] = 0.9, -0.9  # 6 right, 14 left
    p[1, :30] = 0.9  # all of them right
    r = {f"prefers_{a}": np.stack([p, np.ones_like(p)], 1) for a in exp4.LIVES}
    r |= {f"apart_{a}": np.zeros((2, 2)) for a in exp4.LIVES}
    r |= {f"heard_{a}": np.zeros((2, 4)) for a in exp4.LIVES}
    r |= {f"meta_{a}": np.zeros((2, 3)) for a in exp4.LIVES}
    m = exp4.per_wiring(r)
    assert np.isclose(m["fewer_room"], 6 / 48 / 2) and np.isclose(m["more_room"], 44 / 48 / 2)
    assert m["covered_room"] == 0.5 and m["one_sided_room"] == 0.5


def test_the_change_comes_at_half_time(monkeypatch: pytest.MonkeyPatch) -> None:
    plans = {k: exp5.touched((1,), (2,), (3,), k) for k in ("swap", "stay", "gone")}
    assert all(len(p) == 480 and p[:240] == plans["stay"][:240] for p in plans.values())
    assert set(plans["swap"][240:]) == {(1,), (3,)} and set(plans["gone"][240:]) == {(1,), ()}
    assert set(plans["stay"][240:]) == {(1,), (2,)}
    w, places = alike.wiring(41, fixed_in=True), []
    monkeypatch.setattr(alike.Field, "poke", lambda _, place, **how: places.append(tuple(place)))
    r = alike.live(w, 1, "", exp2.FIXED, 0.0, touches=[(1,), (), (2,)], keep=(1,))
    assert places == [(1,), (2,)] and len(r["kept"]) == 1 and len(r["path"]) == 3


def test_given_touches_are_the_same_life() -> None:
    w = alike.wiring(41, fixed_in=True)
    touches = [alike.LEFT, alike.RIGHT] * 60
    n = alike.LIVE_MS // alike.EVERY_MS
    a = alike.live(w, 1, "apart", exp2.FIXED, 0.0)["state"]
    b = alike.live(w, 1, "", exp2.FIXED, 0.0, touches=(touches * 4)[:n])["state"]
    assert np.array_equal(a.w, b.w) and np.array_equal(a.tau, b.tau)


def test_who_changes_jobs() -> None:
    x, born = np.zeros((1, 4, 12, 176)), np.arange(128, 176)
    x[0, 1, 0, 128], x[0, 2, 0, 129], x[0, 1:, 0, 130] = 9, 9, 3
    s = exp5.shares(x, born)
    assert np.allclose(s.sum(0), 1) and s[0, 0] > 0.5 and s[1, 1] > 0.5 and s[:, 2:].max() < 0.5
    half, end = np.full((3, 48), 1 / 3), np.full((3, 48), 1 / 3)
    half[1, :10] = end[2, :4] = end[1, 4:6] = 0.9  # ten work for B; four go to C, two stay
    r = {f"shares_{a}": np.stack([half, end])[None] for a in exp5.LIVES}
    r |= {f"meta_{a}": np.zeros((1, 3)) for a in exp5.LIVES}
    _, m = exp5.numbers({k: np.stack([v, v]) for k, v in r.items()})
    assert np.isclose(m["B_to_C_swap"], 0.4) and np.isclose(m["B_keeps_swap"], 0.2)
    assert m["none_to_C_swap"] == 0 and np.isclose(m["B_end_swap"], 2 / 48)


def test_kinds_are_hills_with_a_valley_between() -> None:
    rng = np.random.default_rng(1)
    one = rng.normal(size=(12, 96, 1))
    two = one * 0.3 + np.where(rng.random(one.shape) < 0.3, 2.0, -1.0)
    assert exp6.kinds(two, (2,), 50)["2_high"] < exp6.GAP < 1 < exp6.kinds(one, (2,), 50)["2"]
    assert exp6.kinds(two, (3,), 50)["3"] > 1  # one of the two is cut: no third kind


def test_one_property_is_dealt_and_the_others_stay() -> None:
    w = alike.wiring(41, True, exp6.REACH)
    how = {"touches": [exp6.PLACES[k % 3] for k in range(60)], "steps": [alike.SLOW, 0.0] * 30}
    s = alike.live(w, 1, "", exp6.OWN, 0.0, choice=exp6.CHOICE, lot=[1], **how)["state"]
    turn = np.roll(np.arange(48), 5)
    ends = exp3.inputs(w, s.w)
    for what in exp6.CARRIERS:
        d = exp6.dealt(w, s, what, turn)
        for name, there in (("side", d.side), ("hold", d.tau), ("threshold", d.base)):
            here = {"side": s.side, "hold": s.tau, "threshold": s.base}[name]
            assert np.array_equal(there[w.born], here[w.born[turn] if name == what else w.born])
        same = exp3.inputs(w, d.w)
        assert np.allclose(same, ends[turn] if what == "inputs" else ends)
        assert (what in ("inputs", "outputs")) == (not np.array_equal(d.w, s.w))


def test_a_slow_touch_is_another_life() -> None:
    w = alike.wiring(41, True)
    lives = [alike.live(w, 1, "", exp2.FIXED, 1.0, touches=[(1, 2, 3, 4)] * 20, steps=steps)
             for steps in (None, [0.0] * 20, [alike.SLOW] * 20)]  # fmt: skip
    a, b, c = (r["state"].w for r in lives)
    assert np.array_equal(a, b) and not np.array_equal(a, c)
