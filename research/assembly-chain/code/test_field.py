"""python -m pytest research/assembly-chain/code/test_field.py  (needs cc and Python 3.12+)"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from field import Field

from sparkbrain.runtime import FieldPhysics, LiveField, stroke


def _live(seed, topology, ms_before, ms_after):
    live = LiveField(FieldPhysics(), noise_seed=seed, topology_seed=topology)
    rows = [s for _ in range(ms_before) for s in live.step()]
    live.inject(stroke("forward"))
    return rows + [s for _ in range(ms_after) for s in live.step()]


def test_same_spikes_as_the_runtime():
    for seed, topology in ((0, 41), (7, 43)):
        want = sorted(_live(seed, topology, 800, 500))
        f = Field(FieldPhysics(), seed, 1300, topology)
        t0, u0 = f.run(800)
        f.inject(stroke("forward"))
        t1, u1 = f.run(500)
        got = sorted(zip(np.r_[t0, t1].tolist(), np.r_[u0, u1].tolist(), strict=True))
        assert len(want) > 200 and got == want


def test_branch_leaves_the_original_alone():
    a, b = (Field(FieldPhysics(), 3, 1500) for _ in range(2))
    a.run(700), b.run(700)
    twin = a.branch()
    twin.cut(np.isin(twin.src, twin.receptors))
    twin.inject(stroke("backward"))
    twin.run(300)
    same = a.branch().run(300)
    got, want = a.run(300), b.run(300)
    assert all(np.array_equal(x, y) for x, y in zip(got, want, strict=True))
    assert all(np.array_equal(x, y) for x, y in zip(same, want, strict=True))
