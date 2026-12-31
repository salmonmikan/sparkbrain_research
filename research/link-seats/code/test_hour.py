"""What is taught later never contradicts the first order, and the lines read as in the plan."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import hour


def test_the_first_order_is_left_alone():
    got = hour.drawn(5, 14001, [0, 9, 20, 30, 40, 50], 30)
    assert len(got) == 30 and sorted(got[0] + got[1]) == list(range(6))
    assert all(set(o) == set(got[1]) and len(o) == 3 for o in got[1:])
    assert all(a != b for a, b in zip(got, got[1:], strict=False))
    assert len(set(got[1:])) == 6


def made(gain, fresh, end, n=12, wirings=6):
    """Lives in which the late orders gain ``gain`` and the first is worth 0.4, then ``end``."""
    taught = np.array([hour.drawn(5, 14001 + w, [0, 9, 20, 30, 40, 50], n) for w in range(wirings)])
    looks = np.zeros((wirings, len(hour.ARMS), n, 2, 6, 6))
    newborn = np.zeros((wirings, len(hour.ARMS), hour.LATE, 2, 6, 6))

    def put(m, o, x):
        m[..., o[0], o[1]] = m[..., o[1], o[2]] = m[..., o[0], o[2]] = x

    for w in range(wirings):
        wobble = 0.001 * w
        for r, o in enumerate(taught[w]):
            put(looks[w, :, r, 1], o, (gain if r else 0.4) + wobble)
            if r:
                put(looks[w, :, r, 0], taught[w][0], end + wobble)
            if r >= n - hour.LATE:
                put(newborn[w, :, r - n + hour.LATE, 1], o, fresh + wobble)
    alone = looks[:, 0]
    return {
        "looks": looks,
        "newborn": newborn,
        "alone": alone,
        "orders": taught,
        "counts": np.ones((wirings, len(hour.ARMS), n, 3)),
        "wiring": np.arange(wirings),
        "tried": np.array(wirings),
    }


def test_the_lines():
    out = hour.summarise(made(0.3, 0.4, 0.3))
    a = hour.ASKED
    assert abs(out[f"learns_{a}"][0] - 0.1) < 0.01 and abs(out[f"remembers_{a}"][0] - 0.1) < 0.01
    assert out["verdict"]["answer"] == "yes" and out[f"both_met_in_{a}"] == 6
    assert hour.summarise(made(0.1, 0.4, 0.3))["verdict"][f"learns_{a}"] == "missed"
    assert hour.summarise(made(0.3, 0.4, 0.1))["verdict"][f"remembers_{a}"] == "missed"
    assert hour.summarise(made(0.3, 0.4, 0.1))["verdict"]["answer"] == "no"
