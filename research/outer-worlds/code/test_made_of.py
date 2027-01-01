"""Checks of experiment 6's code (not of its results)."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import groups  # noqa: E402
import made_of  # noqa: E402
import side_links  # noqa: E402
from field import State, net  # noqa: E402


def _field(seed: int = 17090) -> tuple:
    w = net(seed)
    inner = np.setdiff1d(np.arange(w.n), w.receptors)
    return w, inner, groups.columns(seed, w.n)


def test_the_hand_raises_the_side_measure_by_what_was_asked() -> None:
    w, inner, col = _field()
    rng = np.random.default_rng(1)
    weights = w.w * rng.uniform(0.2, 2.0, len(w.w))
    before = side_links.lean_of(w, weights, col, inner)
    for rise in (0.4, 1.6):
        turned, a = made_of.turn(w, weights, col, inner, rise)
        assert 0 < a < 1
        assert side_links.lean_of(w, turned, col, inner) - before == pytest.approx(rise, abs=1e-6)
        with_, against = made_of.with_and_against(w, col, inner)
        rest = ~(with_ | against)
        assert np.array_equal(turned[rest], weights[rest])
        assert (turned[with_] <= made_of.CAP * w.w[with_] + 1e-12).all()
        assert (turned[with_] >= weights[with_] - 1e-12).all()
        assert (turned[against] <= weights[against] + 1e-12).all()
    same, a = made_of.turn(w, weights, col, inner, 0.0)
    assert a == 0 and np.array_equal(same, weights)
    with pytest.raises(ValueError):
        made_of.turn(w, weights, col, inner, 50.0)


def test_the_links_turned_are_within_one_side_and_no_link_is_both() -> None:
    w, inner, col = _field()
    with_, against = made_of.with_and_against(w, col, inner)
    assert not (with_ & against).any()
    both = with_ | against
    assert np.isin(w.src[both], inner).all() and np.isin(w.dst[both], inner).all()
    left = (col[w.src] <= 6) & (col[w.dst] <= 6)
    right = (col[w.src] >= 9) & (col[w.dst] >= 9)
    assert (left | right)[both].all()
    step = col[w.dst] - col[w.src]
    assert (step[with_ & left] > 0).all() and (step[with_ & right] < 0).all()


def test_the_three_parts_make_the_whole() -> None:
    w, inner, _ = _field()
    rng = np.random.default_rng(2)

    def some() -> State:
        return State(rng.normal(size=len(w.w)), rng.normal(size=w.n), rng.normal(size=w.n),
                     rng.normal(size=w.n))  # fmt: skip

    into, of = some(), some()
    state = into
    changed = np.zeros(len(w.w), dtype=int)
    for part in made_of.PARTS:
        one = made_of.with_part(w, into, of, part, inner)
        changed += one.w != into.w
        state = made_of.with_part(w, state, of, part, inner)
    assert (changed[w.w != 0] <= 1).all() and changed.sum() == len(w.w)
    for name in ("w", "base", "tau", "side"):
        assert np.array_equal(getattr(state, name), getattr(of, name))


def test_moved_is_zero_at_the_start_and_one_at_the_goal() -> None:
    rng = np.random.default_rng(3)
    start_map, goal_map = rng.normal(size=60), rng.normal(size=60)

    def seen(m: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        return m + rng.normal(0, 0.05, 60), m + rng.normal(0, 0.05, 60)

    start, goal = seen(start_map), seen(goal_map)
    assert made_of.moved(start, start, goal)[0] == pytest.approx(0.0, abs=1e-12)
    assert made_of.moved(goal, start, goal)[0] == pytest.approx(1.0, abs=0.05)
    half = seen((start_map + goal_map) / 2)
    assert made_of.moved(half, start, goal)[0] == pytest.approx(0.5, abs=0.05)


def test_arms_are_filed_under_the_world_their_field_started_from() -> None:
    assert [made_of.world_of(a) for a in ("d0", "d4", "h_in", "nat", "n0", "s_self")] == [
        "S", "S", "S", "H", "N", "N"]  # fmt: skip
    assert made_of.arm_path("out", "s_in", 7).as_posix() == "out/s_in/raw/first30_seed7_N.npz"


def test_one_small_wiring_and_its_lines(tmp_path: Path) -> None:
    made = made_of.one_wiring((17090, 2, 4000, str(tmp_path), (0, 1)))
    arms = [arm for arm, _, _ in made]
    assert arms == ["d0", "d1", "nat", "n0", "h_in", "h_edge", "h_self", "s_in", "s_edge",
                    "s_self"]  # fmt: skip
    per = {arm: {"17090": made_of.measure(path) | {"a": a}} for arm, path, a in made}
    assert per["d1"]["17090"]["side_links"] - per["d0"]["17090"]["side_links"] == pytest.approx(
        made_of.UNIT, abs=1e-4)
    parts = {"17090": made_of.parts_moved({arm: path for arm, path, _ in made})}
    assert set(parts["17090"]) == {f"moved__{m}_{p}" for m in "hs" for p in made_of.PARTS} | {
        "apart__h", "apart__s", "alike__h", "alike__s"}  # fmt: skip
    judged = made_of.judge(per, parts)
    assert {"M0_the_measure_and_the_hand_are_sound", "K0_the_maps_are_apart_enough_to_ask",
            "K_h_main_carrier"} <= set(judged["lines"])  # fmt: skip
