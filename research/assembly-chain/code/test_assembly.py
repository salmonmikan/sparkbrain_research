"""The readout and the judgement, on made-up data where the answer is known."""

import importlib.util
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import assembly as asm

# Other themes have a run.py too, so this one is not loaded under the bare name "run".
_spec = importlib.util.spec_from_file_location(
    "assembly_chain_run", Path(__file__).with_name("run.py")
)
run = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(run)


def test_find_recovers_planted_groups():
    rng = np.random.default_rng(0)
    truth = [np.arange(0, 6), np.arange(6, 12), np.arange(12, 18)]
    bins = rng.random((4000, 24)) < 0.05
    for g in truth:
        on = rng.random(4000) < 0.1
        bins[:, g] |= on[:, None] & (rng.random((4000, 6)) < 0.8)
    found = asm.find(bins.astype(np.int16))
    assert sorted(map(tuple, found)) == sorted(map(tuple, truth))


def test_onset_needs_half_and_a_silent_gap():
    m = np.zeros((60, 4), bool)
    m[5, 0] = m[8, 1] = True  # half on at 8, stays on through 14
    m[20, 2] = True  # a quarter is not enough
    m[40, :2] = True
    ms, a = asm.onsets(m, [np.arange(4)])
    assert ms.tolist() == [8, 40] and a.tolist() == [0, 0]


def test_links_stay_inside_trial_and_window():
    trial, ms, a = np.array([0, 0, 0, 1]), np.array([0, 30, 60, 61]), np.array([0, 1, 2, 0])
    got = asm.link_counts(trial, ms, a, 3, 2)
    assert got.sum() == 2 and got[0, 0, 1] == 1 and got[0, 1, 2] == 1


def test_forced_choice_and_decode_are_even_without_signal():
    rng = np.random.default_rng(1)
    x, y, z = (rng.poisson(1.0, (4000, 8)).astype(float) for _ in range(3))
    assert abs(run.forced_choice(x, y, z).mean() - 0.5) < 0.03
    assert abs(run.decode(x, y, 40).mean() - 0.5) < 0.03
    y[:, 0] += 2
    assert run.decode(x, y, 40).mean() > 0.8


def test_swap_keeps_times_and_what_came_on_when():
    r = object.__new__(run.Reading)
    rng = np.random.default_rng(2)
    ms, a = rng.integers(0, 50, 500), rng.integers(0, 5, 500)
    _, ms2, a2 = r.swapped((np.arange(500), ms, a), rng)
    assert (ms2 == ms).all() and (a2 != a).any()
    for b in range(5):
        assert sorted(a[ms // 10 == b]) == sorted(a2[ms // 10 == b])
