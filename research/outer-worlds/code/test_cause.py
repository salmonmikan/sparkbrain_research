"""Checks of the cause experiment (experiment 3): the switches, the measures, the judging."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import cause  # noqa: E402
import rear  # noqa: E402
import slow  # noqa: E402
from field import Field, net  # noqa: E402

SEED = 17090


def short_life(variant: str, world: str = "R", n: int = 40) -> dict:
    return cause.raise_field(SEED, world, 6, variant, n)


def test_switches_off_leave_todays_rule_as_it_was() -> None:
    """With both switches off the engine gives the field slow.py raised, bit for bit."""
    got, old = short_life("today"), slow.raise_field(SEED, "R", 6, 40)
    assert np.array_equal(got["state"].w, old.w) and np.array_equal(got["state"].base, old.base)
    assert float(got["cut"].sum()) == 0.0


def test_each_switch_changes_the_life_and_only_anti_cuts() -> None:
    today = short_life("today")["state"].w
    born = np.asarray(net(SEED).w, dtype=float)
    for variant in ("win5", "inh8", "first30", "anti", "anti_first"):
        got = short_life(variant)
        assert not np.array_equal(got["state"].w, today), variant
        assert (float(got["cut"].sum()) > 0) == ("anti" in variant), variant
        assert float(got["state"].w[born > 0].min()) >= 0.0
        assert np.array_equal(got["state"].w[born <= 0], born[born <= 0]), variant


def test_first_quiet_lets_links_grow_less_often() -> None:
    assert short_life("first30")["grown"].sum() < short_life("today")["grown"].sum()


def test_the_window_is_put_back_after_a_variant() -> None:
    import field

    before = field.WIRE
    w = net(SEED)
    cause.living(w, SEED, 10, "win5")
    assert field.WIRE == before
    plain = Field(w, SEED, rear.SETTLE_MS, rear.LIFE)
    assert plain.run(100).sum() >= 0


def test_lean_counts_rightward_against_leftward_links() -> None:
    amount = np.array([3.0, 1.0, 5.0, 2.0])
    step_x = np.array([1.0, -1.0, 0.0, 2.0])
    on = np.array([True, True, True, False])
    assert cause.lean(amount, step_x, on) == 0.5
    assert cause.lean(np.zeros(4), step_x, on) == 0.0


def test_spread_is_right_minus_left_around_each_touch() -> None:
    x = np.arange(16, dtype=float)
    inner = np.arange(16)
    rows = np.zeros((len(slow.TOUCHED), 16))
    for k, m in enumerate(slow.TOUCHED):
        rows[k, m + 1 : m + 1 + slow.SIDE] = 3.0
        rows[k, m - slow.SIDE : m] = 1.0
    assert abs(cause.spread(rows, x, inner) - 0.5) < 1e-12
    mirrored = np.where(rows == 3.0, 1.0, np.where(rows == 1.0, 3.0, 0.0))
    assert abs(cause.spread(mirrored, x, inner) + 0.5) < 1e-12


def fake(shift: dict[str, float]) -> dict:
    """Six variants, one step, 12 wirings; R - L is ``shift[variant]`` plus a little noise."""
    rng = np.random.default_rng(3)
    per: dict = {}
    for variant in cause.VARIANTS:
        worlds: dict = {"R": {}, "L": {}}
        for s in range(12):
            noise = rng.normal(0, 0.01, len(cause.METRICS))
            worlds["R"][str(s)] = {m: shift[variant] + noise[i]
                                   for i, m in enumerate(cause.METRICS)}  # fmt: skip
            worlds["L"][str(s)] = {m: 0.0 for m in cause.METRICS}
        per[variant] = {"6": worlds}
    return per


def test_judge_reads_each_line_from_r_minus_l() -> None:
    shift = {v: 0.0 for v in cause.VARIANTS} | {"first30": 0.3, "anti": -0.3}
    lines = cause.judge(fake(shift))["lines"]
    assert all(lines["first30"]["step6"][k] for k in cause.LINES)
    assert lines["first30"]["step6"]["D_more_is_left_than_under_todays_rule"] is True
    assert not any(lines["anti"]["step6"].values())
    assert "D_more_is_left_than_under_todays_rule" not in lines["today"]["step6"]
    assert lines["win5"]["step6"]["D_more_is_left_than_under_todays_rule"] is False
