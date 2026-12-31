"""The lines read as in the plan."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import test_hour
import touch


def test_the_lines(monkeypatch):
    monkeypatch.setattr(test_hour.hour, "ARMS", touch.ARMS)
    good, closed = test_hour.made(0.3, 0.4, 0.3), test_hour.made(0.1, 0.4, 0.3)
    forgets = test_hour.made(0.3, 0.4, 0.1)
    got = touch.summarise(good)["verdict"]
    assert got["answer"] == "own does both" and got["do_both"] == list(touch.ARMS)
    raw = dict(good)
    raw["looks"] = np.stack([forgets["looks"][:, 0], good["looks"][:, 1]], 1)  # direct, own
    out = touch.summarise(raw)
    got = out["verdict"]
    assert got["remembers_direct"] == "missed" and got["learns_direct"] == "met"
    assert got["do_both"] == ["own"] and got["answer"] == "own does both"
    assert got["keeps_more"] == "met" and abs(out["keeps_more"][0] - 0.2) < 0.01
    for bad in (forgets, closed):
        assert touch.summarise(bad)["verdict"]["answer"] == "own does not do both"
