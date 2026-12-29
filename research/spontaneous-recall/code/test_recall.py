"""Nothing comes in after the teaching, the taught field is the one of assembly-chain, and
runs through the three places are counted as the plan says."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import recall
from recall import grow, grown, order, relay

TOP, PHYSICS = 34, order.FieldPhysics(inhibition=2.0)


def test_same_field_as_assembly_chain():
    live, old, new = recall.teach(3, "LMR", TOP, PHYSICS, 2000)
    ref, lives = order.Field(PHYSICS, 0, 1, TOP), []

    def prepare(field):
        grow.use(field, ref.src, ref.dst, ref.w, grown.GROWTH["grow"], 3)
        lives.append(field)

    cycles = relay.cycles("LMR", 3, recall.CYCLES)
    assert order.train(3, TOP, cycles, PHYSICS, grown.WIDE, prepare) == old
    assert np.array_equal(grow.born(lives[0]), new) and len(new) > 50
    # writing down who fires changes nothing and misses nothing
    twin, _, _ = recall.teach(3, "LMR", TOP, PHYSICS, 2000)
    t, u = recall.spikes(live, 2000)
    trace = twin.run(2000)
    assert len(t) == trace.sum() > 0
    assert np.array_equal(np.bincount(u, minlength=live.n), twin.counts)
    assert np.array_equal(live._get()[0], twin._get()[0])
    assert (np.diff(t) >= -1).all() and t.min() >= 0 and t.max() <= 2000


def test_nothing_taught_gets_no_input():
    live, _, new = recall.teach(3, "none", TOP, PHYSICS, 0)
    assert live.t == live.total_ms and len(new) == 0


def test_runs():
    def count(a, b, c):
        return recall.runs(*(np.array(x, dtype=int) for x in (a, b, c)))

    assert count([10], [50], [90]) == 1
    assert count([10], [90], [170]) == 1  # 80 ms is still a step, 81 is not
    assert count([10], [91], [120]) == 0
    assert count([10], [10], [50]) == 0  # at once is no step
    assert count([90], [50], [10]) == 0
    assert count([10, 20], [50], [90]) == 1  # one run, not one per onset
    assert count([10, 200], [50, 240], [90, 280]) == 2
    assert count([10], [20, 60], [130]) == 1  # any onset of the middle will do
    assert count([], [50], [90]) == 0


def test_no_noise_reads_the_same_field():
    """With the noise left on, no_noise.held gives the onsets recall.life writes down."""
    import no_noise

    owner = np.repeat(np.arange(8), 16)
    who = [1, 3, 5]
    rows, _ = recall.life((3, "LMR", TOP, owner, PHYSICS, who, 2000, "grow"))
    f = no_noise.held(3, "LMR", TOP, PHYSICS)
    f.run(recall.SETTLE_MS)
    t, u = f.run(2000)
    raster = recall.asm.ms_raster(t - recall.SETTLE_MS, u, 2000, f.n)
    ms, a = recall.asm.onsets(raster, [np.flatnonzero(owner == j) for j in who])
    first = rows[rows[:, 0] == 0]
    assert np.array_equal(first[:, 1], a) and np.array_equal(first[:, 2], ms)
    f.use_noise((np.zeros(f.total_ms + 1, np.int32), np.zeros(1, np.int32), np.zeros(1)))
    assert len(f.run(5000)[0]) < len(t)
