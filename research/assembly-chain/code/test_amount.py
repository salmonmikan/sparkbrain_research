"""The statistics of amount.py, where the answer is known."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import amount
import relay


def test_more_cycles_begin_with_the_same_ones():
    assert relay.cycles("LMR", 7, 80)[:20] == relay.cycles("LMR", 7)
    for n in amount.AMOUNTS:
        assert len(relay.cycles("shuffled", 7, n)) == n


def test_sign_p():
    assert amount.sign_p(0, 0) == 1
    assert amount.sign_p(5, 0) == pytest.approx(0.0625)
    assert amount.sign_p(3, 3) == 1


def test_wiring_change():
    rng = np.random.default_rng(0)
    links = 800
    order, other = rng.normal(size=(2, links))
    w = np.zeros((len(amount.CONDITIONS) - 1, 2, links))
    at = {c: i - 1 for i, c in enumerate(amount.CONDITIONS)}
    for name, c in amount.NAMES.items():
        size = {"5": 0.5, "keep": 1.0}.get(name, 1.0)
        w[at["LMR", *c]] = size * (other if name == "keep" else order)
    w += rng.normal(scale=0.1, size=w.shape)  # each half of the lives has its own noise
    got = amount.wiring_change(w)
    assert got["order_5"] == pytest.approx(0.5, abs=0.02)
    assert got["order_20"] == pytest.approx(1, abs=0.02)
    assert got["like_320_5"] == pytest.approx(1, abs=0.03)
    assert abs(got["like_320_keep"]) < 0.15


def _wiring(over, passes, topology=0):
    """``over``: how far the taught order leads after each amount."""
    row = {}
    for name in amount.NAMES:
        x = over[name] if name in over else over["20"]
        for k in ("taught", "reverse", "shuffled", "taught_LR", "taught_RL"):
            row[f"{k}_{name}"] = [x, 0, 0]
        for k in ("reverse", "shuffled"):
            row[f"over_{k}_{name}"] = row[f"calm_over_{k}_{name}"] = [x, 0, 0]
        row |= {f"{k}_{name}": 0.0 for k in ("null", "runaway", "burst", "order", "like_320")}
        row[f"passes_{name}"] = name in passes
    return row


def test_lines():
    rng = np.random.default_rng(1)
    rows = []
    for i in range(32):
        a, b, c, d = 0.1 + rng.normal(scale=0.01, size=4)
        rows.append(_wiring({"5": b, "20": a, "80": a + c, "320": d - 0.09}, ["80"] * (i < 24)))
    got = amount.at_strength(rows)["verdict"]
    assert got["5"]["level"] and not got["5"]["more"] and not got["5"]["less"]
    assert got["80"]["more"] and got["80"]["more_wirings"] and got["80"]["general"]
    assert got["320"]["less"] and not got["320"]["general"]
    rows[0]["passes_80"] = False
    assert not amount.at_strength(rows)["verdict"]["80"]["general"]


def test_events_come_back():
    owner = np.array([0, 0, 1, 2])
    n = 2
    row = np.array([[1, 3, 17, 2]])  # poke, branch, ms, Assembly
    high = np.zeros((81, 2))
    raw = amount.pack([(row, high, None)] * (n * 2), n) | {"seeds": np.arange(n), "owner": owner}
    on = amount.came_on(raw, 1)
    assert on.sum() == n and on[:, 1, 3, 2, 17].all()
    assert raw["highs"].shape == (2, n, 81, 2)
