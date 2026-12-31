"""The runtime's two switches (``--grow``, ``--own``) are the rules of the experiments."""

import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import give
import in_runtime
from keep import grow, order, relay

from sparkbrain.runtime import RECOMMENDED, LiveField, UsePlasticity, UseRule

NEW = {
    "experiment": UseRule(idle=0.01, forget=0.25, window_ms=60.0, count="input"),
    "today": RECOMMENDED,
}


@pytest.mark.parametrize(
    ("rule", "inhibition", "topology", "own"),
    [("experiment", 2.0, 320, 0.0), ("experiment", 2.0, 34, 0.1), ("today", 4.0, 322, 0.1)],
)
def test_same_spikes_and_weights(rule: str, inhibition: float, topology: int, own: float) -> None:
    give.install()
    physics, cycles = order.FieldPhysics(inhibition=inhibition), relay.cycles("LMR", 3, 10)
    ref = in_runtime.field(7, topology, physics, in_runtime.RULES[rule], 8, own, 18_000)
    mech = UsePlasticity(replace(NEW[rule], grow=8, own=own))
    live = LiveField(physics, noise_seed=1_000_007, topology_seed=topology, mechanisms=[mech])

    def both(ms: int) -> None:
        trace, spikes = ref.run(ms), live.run(ms, bin_ms=1)
        assert (spikes.sum(1) == trace).all() and (spikes.sum(0) == ref.counts).all()

    both(3000)
    for pokes in cycles:
        ref.inject(pokes)
        live.inject(pokes)
        both(500)
    both(10_000)
    new = {(int(s), int(t)): w for s, t, w, _ in grow.born(ref)}
    assert len(new) > 50 and set(new) == set(mech.grown())
    now = mech.weights()
    assert now[mech.at_start :] == pytest.approx([new[k] for k in mech.grown()], abs=1e-9)
    assert np.abs(ref._get()[0][: mech.at_start] - now[: mech.at_start]).max() < 1e-9
