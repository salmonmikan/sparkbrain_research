"""Only what the links pass on changes, a runaway is no run, and the lines read the right rows."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import edge
from recall import order


def field():
    f = order.Field(order.FieldPhysics(inhibition=2.0), 5, 4000, 34)
    f.run(3000)
    return f


def test_a_copy_can_pass_on_more_alone():
    f = field()
    same, more, untouched = f.branch(), f.branch(), f.branch()
    order.lib().sim_weights(same.ptr, order._d(f.w * 1.0))
    order.lib().sim_weights(more.ptr, order._d(f.w * 3.0))
    a, b, c = (x.run(1000) for x in (same, more, untouched))
    assert np.array_equal(a[0], c[0]) and np.array_equal(a[1], c[1])
    assert len(b[0]) > len(c[0])
    assert np.array_equal(f.run(1000)[0], c[0])


def made_up():
    n, units = 2, 10
    spikes = np.zeros((3, n, len(edge.GAINS), edge.REPS, 3, edge.SEE_MS // edge.BIN_MS), np.uint16)
    chain = ((0, 5), (1, 45), (2, 90))  # left, middle, right
    usual = edge.GAINS.index(1.0)
    # taught LMR, left poked: a run in repetitions 3 and 4 of the first life
    rows = [(0, 0, usual, k, 1, p, ms) for k in (3, 4) for p, ms in chain]
    spikes[0, 0, usual, 4, 1, 30:] = 5  # 10 units: half a spike each in every late bin
    spikes[0, 1, usual, 4, 1, 30:49] = 5  # stops one bin before the end
    return {
        "usable": np.array(True),
        "seeds": np.arange(n),
        "owner": np.zeros(units, int),
        "who": np.array([0, 1, 2]),
        "spikes": spikes,
        "onsets": np.array(rows),
        "rest": np.zeros((3, n, len(edge.GAINS))),
    }


def test_a_run_that_ends_in_a_runaway_is_not_counted():
    out = edge.summarise(made_up(), 1)
    one = round(0.5 / 2 / edge.REPS, 5)  # one run, averaged over the two directions and lives
    assert out["through_1_own"] == one and out["order_1"] == one
    assert out["through_1_reverse"] == 0 and out["through_2_own"] == 0
    assert out["away_1"] == round(1 / (3 * 2 * edge.REPS * 2), 5) and out["away_2"] == 0


def rows(**change):
    base = {f"{k}_{g:g}": 0.2 for k in ("order", "through") for g in edge.GAINS}
    base |= {f"through_{g:g}_reverse": 0.0 for g in edge.GAINS}
    base |= {f"away_{g:g}": 0.0 for g in edge.GAINS}
    base |= {f"extra_{g:g}": [0.0] * 10 for g in edge.GAINS}
    base |= {"order_1": 0.4, "order_1.2": 0.5, "through_2_reverse": 0.1} | change
    return [base | {k: base[k] + x / 100 for k in ("order_1", "order_1.2")} for x in range(4)]


def test_lines():
    def failed(**change):
        return [k for k, v in edge.over_wirings(rows(**change))["lines"].items() if not v]

    assert failed() == [] and edge.over_wirings(rows())["best"]["1.2"] == 4
    assert failed(**{"away_1.2": 0.03}) == ["E1"]
    assert failed(**{"order_0.6": 0.6}) == ["E2"]
    assert failed(order_2=0.45) == ["E5"]
    assert failed(order_2=0.6) == ["E3", "E5"]
    assert failed(through_2_reverse=0.0) == ["E4"]
