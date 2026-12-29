"""New connections: none until asked for, only in the order of firing, and capped like the rest."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import amount
import apart
import grow
import grown
import order
import relay

TOP, PHYSICS = 34, order.FieldPhysics(inhibition=2.0)
CYCLES = relay.cycles("LMR", 3, 20)


def _taught(g=None, rule=order.RULE):
    lives = []

    def prepare(live):
        f = order.Field(PHYSICS, 0, 1, TOP)
        if g:
            grow.use(live, f.src, f.dst, f.w, g, 3)
        lives.append(live)

    old = order.train(3, TOP, CYCLES, PHYSICS, rule, prepare)
    return old, grow.born(lives[0]) if g else None


def test_same_as_before_until_something_grows():
    plain, _ = _taught()
    grow.install()
    assert _taught()[0] == plain
    old, new = _taught(grow.NEVER)
    assert old == plain and not len(new)


def test_what_grows():
    grow.install()
    src, dst, start = apart.links(TOP)
    there = set(zip(src.tolist(), dst.tolist(), strict=True))
    got = {}
    for name, g in grown.GROWTH.items():
        old, new = _taught(g, grown.WIDE)
        ends = [(int(s), int(t)) for s, t in new[:, :2]]
        assert len(ends) > 50 and len(set(ends)) == len(ends)
        assert not there & set(ends) and all(s != t for s, t in ends)
        assert {s for s, _ in ends} <= set(src.tolist())  # only from excitatory units
        births = np.bincount(new[:, 1].astype(int), minlength=128)
        assert births.max() <= g.most
        # new and old ones together stay below what came into a unit at the start or was born
        into = np.bincount(dst, list(old.values()), 128) + np.bincount(
            new[:, 1].astype(int), new[:, 2], 128
        )
        assert (into <= np.bincount(dst, start, 128) + births * g.weight + 1e-6).all()
        got[name] = set(ends)
    assert got["grow"] != got["lot"]


def test_new_ones_follow_the_order_of_firing():
    """Taught left, then middle: more appear from left to middle than the other way round."""
    grow.install()
    left, middle = order.PLACES["L"], order.PLACES["M"]
    new = _taught(grow.Growth(), grown.WIDE)[1]
    x, y = (new[:, i].astype(int) % grow.WIDTH for i in (0, 1))
    onward = (np.isin(x, left) & np.isin(y, middle)).sum()
    back = (np.isin(x, middle) & np.isin(y, left)).sum()
    assert onward > 2 * back


def test_field_has_the_extra_connections_and_nothing_else_changes():
    def rows(f):
        return sorted(zip(f.src.tolist(), f.dst.tolist(), f.w.tolist(), strict=True))

    ref, more = order.Field(PHYSICS, 0, 1, TOP), np.array([[0.0, 127.0, 0.5, 9.0]])
    f = order.Field(PHYSICS, 0, 1, TOP, more)
    assert rows(f) == sorted([*rows(ref), (0, 127, 0.5)])


def test_between_counts_units_without_an_assembly_last():
    owner = np.array([0, 1, -1, 1])
    got = grown.between(owner, np.array([0, 2, 1]), np.array([1, 3, 2]), np.array([1.0, 2.0, 4.0]))
    assert got.tolist() == [[0, 1, 0], [0, 0, 4], [0, 2, 0]]


def _row(over, passes):
    row = {f"{k}_before": 0.0 for k in grown.WIRING}
    for name in grown.NAMES:
        x = over.get(name, 0.1)
        for k in ("taught", "reverse", "shuffled", "taught_LR", "taught_RL", *grown.OVER):
            row[f"{k}_{name}"] = [x, 0, 0]
        row |= {f"{k}_{name}": 0.0 for k in ("null", "burst", "runaway", *grown.WIRING)}
        row[f"passes_{name}"] = name in passes
    return row


def test_lines():
    rng = np.random.default_rng(1)
    rows = []
    for i in range(32):
        a, b, c, d = 0.1 + rng.normal(scale=0.01, size=4)
        over = {"wide20": a, "grow20": b + 0.3, "lot20": c + 0.1, "wide320": d, "lot320": b}
        over["grow320"] = c
        rows.append(_row(over, ["grow20"] * (i < 24)))
    got = grown.over_wirings(rows)["verdict"]
    assert got["new20"]["more"] and got["where20"]["more"] and got["new20"]["more_wirings"]
    assert got["new320"]["level"] and not got["new320"]["more"]
    assert got["general_grow20"] and not got["general_grow320"]
    rows[0]["passes_grow20"] = False
    assert not grown.over_wirings(rows)["verdict"]["general_grow20"]


def test_conditions_are_named_once():
    assert len(set(grown.CONDITIONS)) == len(grown.CONDITIONS) == 1 + 3 * len(grown.NAMES)
    assert set(grown.JUDGED) == {"new20", "where20", "new320", "where320"}
    assert grown.LEVEL == 1 - 0.05 / 4 and amount.TEACH[0] == "LMR"
