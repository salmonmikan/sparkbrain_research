"""Experiment 5's judging: experiment 4's lines at each age, and growth from the youngest."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import groups
import longer

KEYS = ("lean", "answer_right_minus_left", "links_right_minus_left", "prefer_both",
        "drop_own_minus_other", "lean_left_minus_right_side", "order_read", "order_read_far",
        "drop_own", "drop_other", "side_links")  # fmt: skip


def lives(grown: dict[str, dict[str, float]]) -> dict:
    """Twelve wirings at three ages. ``grown[age][world__metric]`` is added to small noise."""
    rng = np.random.default_rng(0)
    per = {}
    for age in ("age240", "age960", "age3840"):
        per[age] = {wd: {} for wd in groups.WORLDS}
        for wd in groups.WORLDS:
            for s in range(12):
                row = {k: grown.get(age, {}).get(f"{wd}__{k}", 0.0) + rng.normal(0, 0.01)
                       for k in KEYS}  # fmt: skip
                per[age][wd][str(s)] = row | {"order_shuffled": 0.5}
    return per


def test_each_age_is_judged_by_experiment_4s_lines() -> None:
    got = longer.judge(lives({"age3840": {"R__lean": 0.5, "L__lean": -0.5}}))
    assert got["judged"]
    assert not got["lines"]["age240"]["P1_the_world_leaves_a_mark"]
    assert got["lines"]["age3840"]["P1_the_world_leaves_a_mark"]
    assert set(got["lines"]["age960"]) == set(got["lines"]["age3840"])


def test_growth_is_the_oldest_minus_the_youngest_wiring_by_wiring() -> None:
    got = longer.judge(lives({
        "age240": {"H__lean_left_minus_right_side": 0.3},
        "age3840": {"H__lean_left_minus_right_side": 0.3, "R__lean": 0.4,
                    "B__drop_own_minus_other": 0.05},
    }))  # fmt: skip
    grow = got["lines"]["growth"]
    assert grow["T1_the_mark_grows"]
    assert not grow["T2_the_sides_grow_apart"]  # there from the start, so not growth
    assert grow["T3_silencing_grows_more_specific_B"]
    assert not grow["T4_silencing_grows_more_specific_H"]
    table = got["mean_low_high"]
    assert abs(table["grow__lean__first30__R_minus_L__age3840_minus_age240"][0] - 0.4) < 0.02
    assert abs(table["grow__lean__first30__R_minus_L__age960_minus_age240"][0]) < 0.02
    assert "age960__side_links__first30__H_minus_S" in table


def test_ages_keep_their_files_apart(tmp_path: Path) -> None:
    assert longer.age_dir(tmp_path, 240) != longer.age_dir(tmp_path, 3840)
    assert longer.AGES_S == (240, 960, 3840)
