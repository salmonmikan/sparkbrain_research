"""With the new parts off, field.c fires like fast.c, which fires like the runtime."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
OTHER = HERE.parents[1] / "use-dependent-forgetting" / "code"
sys.path[:0] = [str(HERE), str(OTHER)]

from fast import FastLive  # noqa: E402
from field import WIRE, Field, Newborns, Rule, State, net  # noqa: E402
from rule import UsePlasticity, UseRule  # noqa: E402

from sparkbrain.runtime import FieldPhysics, poke  # noqa: E402

LEFT = (1, 2, 3, 4, 5)


def _pair(wire: bool, seed: int, topology: int) -> None:
    names = ("eta", "window_ms", "cap", "tau_ms", "hold", "use_tau_ms", "idle",
             "input_tail_ms", "idle_use", "refill_ms", "refill_hz")  # fmt: skip
    mech = UsePlasticity(UseRule(**dict(zip(names, WIRE, strict=True)))) if wire else None
    a = FastLive(FieldPhysics(exc_gain=3.0), seed, mech, 20_000, topology)
    b = Field(net(topology), seed, 20_000, Rule(wire=wire))
    for _ in range(20):
        a.inject(poke(LEFT))
        b.poke(LEFT)
        ta = a.run(1000)
        b.run(1000)
        assert np.array_equal(ta, b.trace)
    assert np.array_equal(a._get()[0], b.state().w[a.pick])
    assert np.array_equal(a._get()[3], b.state().base)


def test_same_as_fast() -> None:
    for wire in (False, True):
        for seed, topology in ((5000, 41), (5003, 52)):
            _pair(wire, seed, topology)


def test_mute_and_state() -> None:
    f = Field(net(41), 1, 4000, Rule(wire=False, threshold=False))
    g = f.clone()
    g.mute([40, 41])
    f.poke(LEFT), g.poke(LEFT)
    a, b = f.run(2000), g.run(2000)
    assert a[40] + a[41] > 0 and b[40] + b[41] == 0
    s = f.state()
    g.load(State(s.w * 0.5, s.base + 0.1, s.tau * 2))
    assert np.allclose(g.state().tau, 36.0) and np.allclose(g.state().w, s.w * 0.5)


def test_tau_moves_only_with_rule() -> None:
    for on in (False, True):
        f = Field(net(41), 1, 20_000, Rule(tau=on))
        f.run(20_000)
        assert (np.ptp(f.state().tau) > 1.0) == on


def test_twins_are_copies_at_birth() -> None:
    w = net(41, 3.0, Newborns(((20, 25, 30), (21, 26, 40)), ((60, 70), (61,)), 0.6, 0.6))
    assert w.n == 132
    for a in (128, 130):
        x, y = (np.sort(w.src[w.dst == u]) for u in (a, a + 1))
        assert np.array_equal(x, y)
