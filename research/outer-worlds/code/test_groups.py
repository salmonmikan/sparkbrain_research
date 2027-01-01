"""Checks of experiment 4's code (not of its results)."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import groups  # noqa: E402
import rear  # noqa: E402


def test_h_touches_what_the_other_worlds_touch() -> None:
    h, b = groups.strokes(17090, "H", 20_000), groups.strokes(17090, "B", 20_000)
    assert [t for t, _ in h] == [t for t, _ in b]
    assert [sorted(o) for _, o in h] == [sorted(o) for _, o in b]
    for world in ("R", "L", "B", "S", "N"):
        assert groups.strokes(17090, world, 20_000) == rear.strokes(17090, world, 20_000)


def test_h_strokes_each_side_its_own_way() -> None:
    made = groups.strokes(17091, "H", 600_000)
    left = [o[0] < o[-1] for _, o in made if min(o) <= 5]
    right = [o[0] < o[-1] for _, o in made if min(o) >= 7]
    middle = [o[0] < o[-1] for _, o in made if min(o) == 6]
    assert 0.85 < np.mean(left) < 0.95
    assert 0.05 < np.mean(right) < 0.15
    assert 0.3 < np.mean(middle) < 0.7


def test_trials_are_balanced() -> None:
    rows, rests = groups.trials(17090, 0, 3)
    assert len(rows) == len(rests) == 2 * 13 * 3
    for g in (0, 1):
        for s in groups.STARTS:
            assert ((rows[:, 0] == g) & (rows[:, 1] == s)).sum() == 3
    again, _ = groups.trials(17090, 1, 3)
    assert not np.array_equal(rows, again)


def test_preference_is_right_minus_left_with_even_sides() -> None:
    rng = np.random.default_rng(0)
    rows, _ = groups.trials(1, 0, 20)
    counts = rng.normal(5.0, 1.0, (len(rows), 6))
    cols = np.array([7.0, 7.0, 7.0, 5.0, 0.0, 15.0])
    right, start = rows[:, 0] == 0, rows[:, 1]
    counts[right, 0] += 2.0  # unit 0 fires more after rightward strokes
    counts[~right, 1] += 2.0  # unit 1 after leftward
    counts[:, 2] += start  # unit 2 only cares where
    away = np.where(start + 1.5 > 5.0, right, ~right)  # unit 3 likes strokes that move away
    counts[away, 3] += 2.0
    counts[right, 4] += 2.0  # an edge unit: every stroke lies on one side of it
    pref = groups.preference(counts, rows, cols)
    assert pref[0] > 1.0 and pref[1] < -1.0 and abs(pref[2]) < 0.3
    assert abs(pref[3]) < 0.3 and pref[4] == 0.0 and pref[5] == 0.0
    use = groups.even_sides(np.arange(16.0))
    assert use.sum(0).tolist() == [0, 0, 2, 4, 6, 8, 10, 12, 12, 10, 8, 6, 4, 2, 0, 0]
    assert groups.judged(np.arange(16.0)).tolist() == [u >= 4 for u in use.sum(0)]


def test_one_small_field_and_its_measures(tmp_path: Path) -> None:
    path = groups.one_field((17090, "H", "first30", 2, 6000, str(tmp_path)))
    assert groups.tag(path) == ("first30", 17090, "H")
    raw = np.load(path)
    assert raw["half_a"].shape == (52, 128) and raw["half_b"].shape == (4, 52, 128)
    sets = [raw[f"set_{k}"] for k in ("right", "left", "control")]
    assert len(np.unique(np.concatenate(sets))) == 32
    assert not np.isin(np.concatenate(sets), raw["receptors"]).any()
    for i, muted in enumerate(sets, start=1):  # a silenced group does not fire
        assert raw["half_b"][i][:, muted].sum() == 0
    got = groups.measure(path)
    assert {"lean", "prefer_both", "drop_own_minus_other", "lean_left_minus_right_side",
            "links_right_minus_left"} <= set(got)  # fmt: skip
    cols = raw["xy"][:, 0]
    assert cols.min() == 0 and cols.max() == 15
    assert groups.judged(cols[np.concatenate(sets)]).all()


def test_judge_reads_the_lines() -> None:
    rng = np.random.default_rng(1)
    keys = ("order_shuffled", "lean", "answer_right_minus_left", "links_right_minus_left",
            "prefer_both", "drop_own", "drop_other", "drop_own_minus_other",
            "lean_left_minus_right_side", "order_read", "order_read_far")  # fmt: skip
    per: dict = {r: {w: {} for w in groups.WORLDS} for r in groups.RULES}
    for r in groups.RULES:
        for w in groups.WORLDS:
            for s in range(12):
                v = {k: float(rng.normal(0, 0.01)) for k in keys}
                v["order_shuffled"] = 0.5
                if r == "first30":
                    v["lean"] += {"R": 0.3, "L": -0.3}.get(w, 0.0)
                    v["prefer_both"] += 5.0 if w == "B" else 0.0
                    v["lean_left_minus_right_side"] += 0.5 if w == "H" else 0.0
                    if w == "H":
                        v["drop_own"], v["drop_other"] = 0.2, 0.05
                        v["drop_own_minus_other"] = 0.15 + float(rng.normal(0, 0.01))
                per[r][w][str(s)] = v
    got = groups.judge(per)
    assert got["judged"]
    assert got["lines"]["first30"] == {
        "P0_the_measure_is_sound": True, "P1_the_world_leaves_a_mark": True,
        "P2_two_preferences_grow_in_one_field": True,
        "P3_each_side_takes_its_own_direction": True,
        "P4_silencing_costs_its_own_direction_B": False,
        "P5_silencing_costs_its_own_direction_H": True,
    }  # fmt: skip
    assert not any(v for k, v in got["lines"]["today"].items() if not k.startswith("P0"))
    assert "lean__first30_minus_today__R_minus_L" in got["mean_low_high"]
