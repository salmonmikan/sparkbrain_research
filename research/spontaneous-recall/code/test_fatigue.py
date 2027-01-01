"""Only the fatigue changes between the forms, and a run is counted as the plan says."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import fatigue
from recall import order


def field(per_spike, total=6000):
    physics = order.FieldPhysics(inhibition=2.0, fatigue_increment=per_spike)
    return order.Field(physics, 5, total, 34)


def same(a, b):
    return all(np.array_equal(x, y) for x, y in zip(a, b, strict=True))


def test_switching_fatigue_is_the_same_as_being_built_with_it():
    usual = field(fatigue.USUAL).run(3000)
    for x in (0.0, 2 * fatigue.USUAL):
        f = field(fatigue.USUAL)
        f.fatigue(x)
        got = f.run(3000)
        assert same(got, field(x).run(3000)) and not same(got, usual)
    f = field(fatigue.USUAL)
    f.fatigue(fatigue.USUAL)
    assert same(f.run(3000), usual)


def test_a_copy_can_lose_its_fatigue_alone():
    f = field(fatigue.USUAL)
    f.run(3000)
    copy, untouched = f.branch(), f.branch()
    copy.fatigue(0.0)
    a, b = copy.run(3000), untouched.run(3000)
    assert not same(a, b) and same(b, f.run(3000))


def test_through():
    def rows(*trials):
        return np.array([(i, "LMR".index(p), ms) for i, x in enumerate(trials) for p, ms in x])

    good = [("L", 5), ("M", 45), ("R", 90)]
    late = [("L", 51), ("M", 80), ("R", 90)]  # the poked place came on too late
    wrong = [("L", 5), ("R", 45), ("M", 90)]
    far = [("L", 5), ("M", 86), ("R", 90)]
    assert fatigue.through(rows(good, late, wrong, far), "LMR") == (3, 1)
    assert fatigue.through(rows(good), "RML") == (0, 0)


def test_summary_reads_the_right_field_and_place():
    n, forms = 1, len(fatigue.FORMS)
    spikes = np.zeros((3, n, forms, fatigue.REPS, 3, 20, 4), np.uint16)
    spikes[0, :, 1, :, 1, 7, 0] = 6  # taught LMR, no fatigue, left poked, in the left place
    spikes[0, :, 1, :, 0, 7, 0] = 2  # which fires 2 of them anyway
    rows = [(0, 0, 1, 3, 1, p, ms) for p, ms in ((0, 5), (1, 45), (2, 90))]
    raw = {
        "usable": np.array(True),
        "seeds": np.arange(n),
        "owner": np.array([0, 0, 1, 1, 2, 2]),
        "who": np.array([0, 1, 2]),
        "spikes": spikes,
        "onsets": np.array(rows),
        "about": np.zeros((3, n, forms, 2)),
    }
    out = fatigue.summarise(raw, 1)
    assert out["stays_none_own"] == 1.0  # (6 - 2) / 2 units, and 0 along the other path
    assert out["through_none_own"] == round(0.5 / fatigue.REPS, 5)
    others = [v for k, v in out.items() if k.startswith(("through", "stays"))]
    assert sum(x != 0 for x in others) == 2
