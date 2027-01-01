"""Checks of experiment 8's code (not of its results)."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import groups  # noqa: E402
import mixed  # noqa: E402
import place  # noqa: E402
import rear  # noqa: E402
from field import net  # noqa: E402

SEED, MS = 17090, 60_000


def test_every_world_is_touched_at_the_same_times_as_experiment_1() -> None:
    times = [t for t, _ in rear.strokes(SEED, "S", MS)]
    for world in ("T", "A8", "B8", "X"):
        assert [t for t, _ in mixed.strokes(SEED, world, MS)] == times
    assert mixed.strokes(SEED, "N", MS) == [] and mixed.strokes(SEED, "0", MS) == []


def test_a_stroke_is_of_one_kind_and_the_shares_are_as_named() -> None:
    for layout, kinds in mixed.LAYOUTS.items():
        assert len(kinds) == 16 and sum(kinds) == 8
        for world in ("T", "A8", "B8"):
            made = mixed.strokes(SEED, world, MS, layout)
            of_a = 0
            for _, four in made:
                assert len({kinds[r] for r in four}) == 1 and len(set(four)) == 4
                members = [r for r in range(16) if kinds[r] == kinds[four[0]]]
                at = members.index(min(four))
                assert sorted(four) == members[at : at + 4]  # neighbours within the kind
                of_a += kinds[four[0]] == 0
            assert abs(of_a / len(made) - mixed.SHARE_A[world]) < 0.08


def test_both_kinds_are_centred_on_the_same_spot_in_the_layout_of_the_main_run() -> None:
    assert mixed.LAYOUT == "two"
    for spot in mixed.SPOTS:
        a, b = mixed.four_of(0, spot), mixed.four_of(1, spot)
        assert np.mean(a) == np.mean(b) == 2 * spot + 3.5
        assert min(a + b) == 2 * spot and max(a + b) == 2 * spot + 7


def test_the_world_without_kinds_keeps_the_stretches_and_mixes_the_kinds() -> None:
    kinds = mixed.LAYOUTS[mixed.LAYOUT]
    t, x = mixed.strokes(SEED, "T", MS), mixed.strokes(SEED, "X", MS)
    both = 0
    for (_, ft), (_, fx) in zip(t, x, strict=True):
        start = min(ft) - min(ft) % 2
        assert len(set(fx)) == 4 and start <= min(fx) and max(fx) <= start + 7
        both += len({kinds[r] for r in fx}) == 2
    assert both / len(x) > 0.9
    of_a = np.mean([kinds[r] == 0 for _, f in x for r in f])
    assert abs(of_a - 0.5) < 0.05


def test_each_group_has_its_own_control_of_the_same_size() -> None:
    pref = np.linspace(2, -2, 40)
    mean = np.arange(40, dtype=float)
    got = mixed.choose(pref, mean, np.arange(40), np.arange(40))
    n = rear.GROUP
    assert list(got["a"]) == list(range(n)) and sorted(got["b"]) == list(range(40 - n, 40))
    assert len(got["control_a"]) == len(got["control_b"]) == n
    assert got["control_a"].mean() < got["control_b"].mean()  # each near its own group's firing
    assert len(got["rest"]) == 40 - 4 * n


def test_the_drop_is_counted_per_silenced_group_and_kind() -> None:
    rows = np.array([(0, 0, 0), (1, 0, 0)] * 10)
    half = np.full((5, 20, 3), 10, dtype=np.uint8)
    half[1, rows[:, 0] == 0] = 5  # silencing the A group halves the answer to kind A
    drop = mixed.silenced_drop(half, rows, np.arange(3))
    assert drop["no_a__a"] == 0.5 and drop["no_a__b"] == 0.0
    assert drop["no_b__a"] == 0.0 and drop["no_control_b__b"] == 0.0


def test_the_receptors_are_laid_in_the_order_of_their_columns() -> None:
    w = net(SEED)
    xy = groups.places(SEED, w.n)
    assert [int(xy[w.receptors[r], 0]) for r in range(16)] == list(range(16))


def test_cells_that_sit_together_and_prefer_alike_are_counted() -> None:
    xy = np.array([(c, r) for r in range(4) for c in range(8)])
    rng = np.random.default_rng(1)
    halves = np.where(xy[:, 0] < 4, 1.0, -1.0) + rng.normal(0, 0.1, len(xy))
    assert mixed.near_alike(halves, xy) > 0.7
    assert abs(mixed.near_alike(rng.normal(size=len(xy)), xy)) < 0.4
    checker = np.where((xy[:, 0] + xy[:, 1]) % 2 == 0, 1.0, -1.0)
    assert mixed.near_alike(checker, xy) < 0


def test_nothing_is_judged_when_the_measure_is_not_sound() -> None:
    keys = [k for k, _, _ in mixed.PAIRS] + [
        "prefer_any_shuffled", "drop_own", "drop_other"]  # fmt: skip
    rng = np.random.default_rng(3)

    def per(shuffled: float) -> dict:
        return {"today": {w: {s: {**{k: float(rng.normal()) for k in keys},
                                  "prefer_any_shuffled": shuffled}
                              for s in range(6)} for w in mixed.WORLDS}}  # fmt: skip

    sound = mixed.judge(per(0.0))
    assert sound["judged"] and all(isinstance(v, bool) for v in sound["lines"]["today"].values())
    unsound = mixed.judge(per(5.0))
    lines = unsound["lines"]["today"]
    assert unsound["judged"] is False and lines["Q0_the_measure_is_sound"] is False
    assert all(v is None for k, v in lines.items() if not k.startswith("Q0_"))


def test_the_trial_strokes_are_those_of_the_world() -> None:
    kinds = mixed.LAYOUTS[mixed.LAYOUT]
    rows, _ = place.trials(SEED, 0, 2)
    for kind, spot, _ in rows:
        four = mixed.four_of(int(kind), int(spot))
        assert {kinds[r] for r in four} == {int(kind)} and len(four) == 4
