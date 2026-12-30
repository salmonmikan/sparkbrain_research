"""How strongly the 20 minutes count changes the use they leave, and only from 0 upward."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import keep
import over
from keep import order

TOP, PHYSICS = 34, order.FieldPhysics(inhibition=2.0)


def test_the_stronger_it_counts_the_more_use(monkeypatch):
    monkeypatch.setattr(over, "WAIT_S", 3)
    keep.install()
    use = {k: over.lived(3, "LMR", TOP, PHYSICS, k, 0)._get()[1].sum() for k in over.COUNTS}
    assert use["c0"] < use["c01"] < use["c03"] < use["c10"]
    plain, *_ = keep.teach(3, "LMR", TOP, PHYSICS, 3000 + over.WAKE_MS)
    plain.run(3000 + over.WAKE_MS)
    assert np.isclose(plain._get()[1].sum(), use["c0"])


def test_the_lines(monkeypatch):
    def verdict(hold, cost):
        got = {f"hold_{k}": x for k, x in zip(("c01", "c03", "c10"), hold, strict=True)}
        got |= {f"cost_{k}": x for k, x in zip(("c01", "c03", "c10"), cost, strict=True)}
        monkeypatch.setattr(over.keep, "means", lambda rows, pairs, level: dict(got))
        return over.over_wirings([])["verdict"]["answer"]

    up, down, flat = [0.2, 0.1, 0.3], [-0.2, -0.3, -0.1], [0.0, -0.04, 0.04]
    assert verdict([up] * 3, [down] * 3) == "trade"
    assert verdict([up] * 3, [flat, down, down]) == "both"
    assert verdict([flat, up, up], [flat, down, down]) == "open"
    assert verdict([up] * 3, [[-0.02, -0.08, 0.04], down, down]) == "open"
