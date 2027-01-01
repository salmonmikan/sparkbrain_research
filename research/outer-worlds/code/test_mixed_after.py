"""The look after experiment 8: which wirings are left out, and that nothing else changes."""

from __future__ import annotations

import mixed_after
import numpy as np


def field(path, whole_a: float, whole_b: float) -> None:
    """A field whose rest answers whole_a spikes to kind A and whole_b to kind B."""
    rows = np.array([[0, 0, 1]] * 4 + [[1, 0, 1]] * 4)
    half = np.zeros((5, 8, 6))
    half[0, :4, 2:] = whole_a / 4
    half[0, 4:, 2:] = whole_b / 4
    half[0, :, :2] = 99.0  # the silenced groups themselves are not the rest
    np.savez(path, half_b=half, rows_b=rows, set_rest=np.array([2, 3, 4, 5]))


def test_the_rest_answers_is_the_smaller_of_the_two_kinds(tmp_path):
    field(tmp_path / "today_seed7_T.npz", 40.0, 12.0)
    assert mixed_after.rest_answers(tmp_path / "today_seed7_T.npz") == 12.0


def test_a_wiring_goes_out_for_its_rule_only_and_for_any_of_its_fields(tmp_path):
    field(tmp_path / "today_seed7_T.npz", 40.0, 0.2)
    field(tmp_path / "today_seed7_X.npz", 40.0, 30.0)
    field(tmp_path / "today_seed8_T.npz", 40.0, 30.0)
    field(tmp_path / "first30_seed7_T.npz", 40.0, 30.0)
    assert mixed_after.left_out(tmp_path) == {"today": {"7": 0.2}}


def test_without_drops_the_wiring_in_every_world_of_that_rule():
    per = {"today": {"T": {"7": 1, "8": 2}, "0": {"7": 3, "8": 4}}, "first30": {"T": {"7": 5}}}
    got = mixed_after.without(per, {"today": {"7": 0.2}})
    assert got == {"today": {"T": {"8": 2}, "0": {"8": 4}}, "first30": {"T": {"7": 5}}}


def test_the_record_names_the_run_it_was_made_from(tmp_path):
    default = mixed_after.command_for(mixed_after.MAIN)
    assert default == "python research/outer-worlds/code/mixed_after.py --out {out}"
    assert mixed_after.where(mixed_after.MAIN) == "research/outer-worlds/results/exp8"
    other = mixed_after.command_for(tmp_path)
    assert other == f"{default} --main {tmp_path.resolve()}"
    inside = mixed_after.MAIN.parent / "exp7"
    assert mixed_after.command_for(inside) == f"{default} --main research/outer-worlds/results/exp7"
