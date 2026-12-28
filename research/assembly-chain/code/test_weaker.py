"""The statistics of weaker.py, where the answer is known."""

import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import order
import weaker


@pytest.mark.parametrize(
    "level, df, limit", [(0.95, 15, 2.1314), (0.95, 7, 2.3646), (0.99, 10, 3.1693)]
)
def test_t_quantile(level, df, limit):
    assert weaker.t_quantile(level, df) == pytest.approx(limit, abs=2e-4)


def test_rate_held_for_50_ms():
    even = np.arange(0, 1000, 10.0)  # one spike every 10 ms from one unit: 100 Hz
    assert order.held(even, 1) == pytest.approx(100)
    assert order.held(np.append(even, [500.0] * 5), 1) == pytest.approx(100)  # a brief burst
    assert order.held(np.append(even, np.arange(500, 550, 10.0)), 1) == pytest.approx(200)
    assert order.held(np.array([]), 1) == 0


def _wiring(topology, inhibition, relay, over, runaway=0):
    flat = {k: [0.1, 0.05, 0.15] for k in weaker.MEASURES}
    flat |= {f"{m}_minus_{a}": [over, 0, 0] for m in weaker.MEASURES for a in weaker.relay.AGAINST}
    won = {k: over > 0.05 for k in ("relay", "middle", "step1", "step2")}
    row = {"topology": topology, "inhibition": inhibition, "usable": True, "verdict": won}
    row |= flat | {"relay": [relay, 0, 0], "relay_null": 0.01, "held_200ms_hz": 20.0}
    row |= {k: [over, 0, 0] for k in ("calm", "calm_minus_reverse", "calm_minus_shuffled")}
    row |= {"relay_LR": [0.1, 0, 0], "relay_RL": [0.01, 0, 0]}
    row |= {"burst_rest": 0.0, "burst_quiet": 0.0, "burst_taught": 0.0}
    return row | {"runaway_lives": runaway}


def test_lines():
    now = {t: _wiring(t, 4.0, 0.01, 0.001 * (t % 3)) for t in range(16)}
    weak = [_wiring(t, 2.0, 0.3, 0.2 + 0.01 * (t % 4)) for t in range(16)]
    got = weaker.at_strength(weak, now)
    assert all(got["verdict"].values()) and got["paired_wirings"] == 16
    assert got["one_way_wirings"] == 16 and got["both_ways_wirings"] == 0
    weak[0]["runaway_lives"] = 1
    assert not weaker.at_strength(weak, now)["verdict"]["relay"]
    few = [_wiring(t, 2.0, 0.1, 0.2 if t < 11 else 0.0) for t in range(16)]
    got = weaker.at_strength(few, now)["verdict"]
    assert got["lean"] and not got["relay"]


def test_calm_leaves_out_the_trials_with_a_burst():
    relay = weaker.relay
    lives, shape = 2, (len(relay.ARMS), 2, len(order.POKES), order.BRANCHES)
    rows = [  # LMR, both lives, poke L, branches 0-9: L, M, R in turn
        (1, j, 1, b, ms, a)
        for j in range(lives)
        for b in range(10)
        for a, ms in enumerate((5, 40, 90))
    ]
    raw = {"events": np.array(rows), "owner": np.arange(3), "seeds": np.arange(lives)}
    raw["rates"] = np.zeros(shape[:2])
    burst = np.zeros((*shape[:2], order.BRANCHES, len(order.POKES)), bool)
    got = weaker.calm(
        raw, {"place_assembly": {"L": 0, "M": 1, "R": 2}}, burst.reshape(*shape[:2], -1)
    )
    assert got["calm"][0] == 0.25 and got["burst_taught"] == 0  # half of L, none of R
    burst[1, :, :10, 1] = True
    got = weaker.calm(
        raw, {"place_assembly": {"L": 0, "M": 1, "R": 2}}, burst.reshape(*shape[:2], -1)
    )
    assert got["calm"][0] == 0 and got["burst_taught"] == 0.25


def test_no_verdict_with_too_few_wirings(tmp_path: Path) -> None:
    row = {"inhibition": 2.0, "burst_rest": 0.5, "held_200ms_hz": 20.0, "runaway_lives": 0}
    for i in range(weaker.WIRINGS):
        d = tmp_path / "inh2" / f"topology{i}"
        d.mkdir(parents=True)
        (d / "summary.json").write_text(json.dumps(row | {"topology": i, "usable": i > 0}))
    got = weaker.across(tmp_path)[0]["inh2"]
    assert (got["run"], got["usable"]) == (weaker.WIRINGS, weaker.WIRINGS - 1)
    assert "verdict" not in got
