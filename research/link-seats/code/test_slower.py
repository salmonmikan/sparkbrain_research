"""The slow field really fades more slowly (a try outside the repo had it the wrong way round), and
the lines read as in the plan."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import slower
import wider
from test_seats import _touched
from test_wider import made


def test_slow_is_slow():
    plain, slow = slower.ARMS["plain"], slower.ARMS["slow"]
    assert slow[0] == plain[0] and slow[1][1:] == plain[1][1:]
    assert slow[1][0] * 4 == plain[1][0] == 30_000
    # in a field that is being taught: more of what was learnt is still in the weights
    moved = []
    for step in (slow[1][0], plain[1][0], 4 * plain[1][0]):
        w, _, born, _ = _touched(step, True)
        moved.append(np.abs(w - born).sum())
    assert moved[0] > 1.5 * max(moved[1:])


def both(gain, left, fresh=0.4):
    raw = made(gain, left, fresh)
    return slower.summarise(raw | {"newborn": np.stack([raw["newborn"]] * 2, 1)})


def test_the_lines():
    assert wider.LONG == slower.LONG and wider.NEW == slower.NEW
    out = both((0.3, 0.3), (0.0, 0.3))
    assert abs(out["keeps_more"][0] - 0.3) < 0.01 and abs(out["takes_more"][0]) < 0.01
    assert abs(out["no_less_goes_in"][0] - 0.04) < 0.01
    assert set(out["verdict"].values()) == {"met", "all"}
    got = both((0.3, 0.1), (0.0, 0.1))["verdict"]
    assert got["keeps_more"] == "met" and got["no_less_goes_in"] == "missed"
    assert got["remembers"] == got["learns"] == "missed" and got["answer"] == "not all"
    assert slower.judge({k: [0.1, -0.1, 0.3] for k in (
        "keeps_more", "no_less_goes_in", "learns_slow", "remembers_slow"
    )})["answer"] == "open"  # fmt: skip
