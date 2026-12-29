"""Two caps instead of one: nothing else may change, and each side must keep its own."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import amount
import apart
import order
import relay
import split

TOP, PHYSICS = 34, order.FieldPhysics(inhibition=2.0)
CYCLES = relay.cycles("LMR", 3, 20)


def _into(dst, w, side):
    return np.bincount(dst[side], w[side], minlength=128)


def test_same_as_before_until_used():
    plain = order.train(3, TOP, CYCLES, PHYSICS)
    split.install()
    assert order.train(3, TOP, CYCLES, PHYSICS) == plain
    all_one = np.zeros(len(plain), bool)  # everything on one side is one cap
    got = order.train(3, TOP, CYCLES, PHYSICS, prepare=lambda live: split.use(live, all_one))
    assert got == plain


def test_each_side_keeps_its_own_cap():
    split.install()
    src, dst, start = apart.links(TOP)
    owner = np.repeat(np.arange(4), 32)  # any grouping will do here
    side = apart.inside(src, dst, owner, "group", TOP)
    plain = np.array(list(order.train(3, TOP, CYCLES, PHYSICS).values()))
    kept = order.train(3, TOP, CYCLES, PHYSICS, prepare=lambda live: split.use(live, side))
    assert list(kept) == list(zip(src, dst, strict=True))
    kept = np.array(list(kept.values()))
    for s in (side, ~side):
        assert (_into(dst, kept, s) <= _into(dst, start, s) + 1e-6).all()
    assert any((_into(dst, plain, s) > _into(dst, start, s) + 1e-3).any() for s in (side, ~side))


def test_random_border_has_the_same_size():
    src, dst, _ = apart.links(TOP)
    owner = np.repeat(np.arange(4), 32)
    group, other = (apart.inside(src, dst, owner, c, TOP) for c in ("group", "random"))
    assert (np.bincount(dst[group], minlength=128) == np.bincount(dst[other], minlength=128)).all()
    assert (group != other).any()


def _wiring(over, passes):
    row = {"own_before": 0.0, "onward_before": 0.0}
    for name in apart.NAMES:
        x = over.get(name, 0.1)
        for k in ("taught", "reverse", "shuffled", "taught_LR", "taught_RL", *apart.OVER):
            row[f"{k}_{name}"] = [x, 0, 0]
        row |= {f"{k}_{name}": 0.0 for k in ("null", "burst", "own", "onward", "runaway")}
        row[f"passes_{name}"] = name in passes
    return row


def test_lines():
    rng = np.random.default_rng(1)
    rows = []
    for i in range(32):
        a, b, c = 0.1 + rng.normal(scale=0.01, size=3)
        over = {"one20": a, "one320": b - 0.08, "group320": b, "group20": c, "random320": b - 0.05}
        rows.append(_wiring(over, ["group320"] * (i < 24)))
    got = apart.over_wirings(rows)["verdict"]
    assert got["holds"]["more"] and got["border"]["more"] and got["explained"]
    assert got["grows"]["level"] and not got["grows"]["more"]
    assert got["general"] and got["more_wirings"]
    rows[0]["passes_group320"] = False
    assert not apart.over_wirings(rows)["verdict"]["general"]


def test_conditions_are_named_once():
    assert len(set(apart.CONDITIONS)) == len(apart.CONDITIONS) == 1 + 3 * len(apart.NAMES)
    assert amount.LEVEL == 1 - 0.05 / 3
