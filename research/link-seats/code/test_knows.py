"""The lines read as in the plan."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import knows
import test_hour


def made(*amounts, lot=0.1):
    raw = test_hour.made(*amounts)
    share = np.full((*raw["counts"].shape[:-1], 1), 0.05)
    young = test_hour.made(0.3, lot, 0.3)["newborn"][:, :1]
    return raw | {"counts": np.concatenate([raw["counts"], share], -1), "young": young}


def test_the_lines(monkeypatch):
    monkeypatch.setattr(test_hour.hour, "ARMS", knows.ARMS)
    good, closed = made(0.3, 0.4, 0.3), made(0.1, 0.4, 0.3)
    raw = good | {"looks": np.stack([closed["looks"][:, 0], good["looks"][:, 1]], 1)}  # told, felt
    out = knows.summarise(raw)
    assert out["verdict"]["answer"] == {"told": "not both", "felt": "both"}
    assert out["verdict"]["learns_told"] == "missed" and out["verdict"]["more_than_lot"] == "met"
    assert abs(out["more_than_lot"][0] - 0.3) < 0.01 and out["teaching_felt"] == 0.05
    same = knows.summarise(made(0.3, 0.4, 0.1, lot=0.4))["verdict"]
    assert same["more_than_lot"] == "undecided" and same["remembers_felt"] == "missed"
