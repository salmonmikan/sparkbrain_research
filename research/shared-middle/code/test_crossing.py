"""The shared middle: same teaching and reading as before, and silencing that silences."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import base  # first: it puts the shared code on the path

# isort: split
import crossing
import order
import two

TOP = 571
AT = dict(zip(two.NAMES, (1, 18, 38, 12, 25, 30), strict=True))


@pytest.fixture(scope="module")
def taught():
    ways = [base.stroke("".join(w), AT) for w in base.orders("shared", "X")]
    return base.teach(3, TOP, [ways[k] for k in base.turns(3, cycles=20)])


def test_teaches_the_same_pokes_in_the_same_turns():
    places = {p: range(s, s + two.SIZE) for p, s in AT.items()}
    for task in crossing.TASKS:
        ways = [base.stroke("".join(w), AT) for w in base.orders(task, "Y")]
        assert [ways[k] for k in base.turns(7)] == two.cycles(task, "Y", 7, places)


def test_reads_what_order_py_reads(taught):
    learned, new = taught
    owner = np.arange(base.PHYSICS.n_units) % 40
    places = {"A": range(AT["A"], AT["A"] + two.SIZE)}
    rows = order.respond(
        3, TOP, owner, learned, base.RUN_MS, 0, base.PHYSICS, new, places
    )[0]  # fmt: skip
    groups = [np.flatnonzero(owner == j) for j in range(40)]
    got = base.Reader(3_000_003, TOP, learned, new, 3).read(
        [(None, None), (base.stroke("A", AT), None)]
    )
    for b, row in enumerate(got):
        for k, (t, u) in enumerate(row):
            who, ms = np.nonzero(base.onsets(t, u, groups, base.RUN_MS))
            want = rows[(rows[:, 0] == k) & (rows[:, 2] == b)][:, 3:]
            assert sorted(zip(ms, who, strict=True)) == sorted(map(tuple, want))


def test_a_silenced_middle_passes_nothing_on(taught):
    """Its own spikes still count in the inhibition that the whole field shares, nothing else."""
    learned, new = taught
    f = base.Reader(5, TOP, learned, new, 6)
    middle = base.zone(AT["M"])
    keep = f.without(middle)
    poke = base.stroke("M", AT)
    n = np.zeros(3)
    for row in f.read([(None, keep), (poke, keep), (poke, None)]):
        n += [np.isin(u, middle, invert=True).sum() for _, u in row]
    assert abs(n[1] - n[0]) < 0.02 * n[0] < abs(n[2] - n[0])


def test_only_the_new_connections_start_to_end_are_taken_out(taught):
    learned, new = taught
    f = base.Reader(5, TOP, learned, new, 1)
    a, b = base.zone(AT["A"]), base.zone(AT["M"])
    gone = np.flatnonzero(~f.no_new(new, a, b))
    want = {(int(s), int(t)) for s, t in new[:, :2] if s in a and t in b}
    assert want and {(int(f.field.src[i]), int(f.field.dst[i])) for i in gone} == want


def test_told_apart():
    rng = np.random.default_rng(0)
    x = rng.random((30, 2, 20, 32)) < 0.3
    assert abs(crossing.told_apart(np.packbits(x, -1)).mean() - 0.5) < 0.05
    x[:, 0, :, :8] = True
    assert crossing.told_apart(np.packbits(x, -1)).mean() > 0.95
