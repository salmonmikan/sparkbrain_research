"""The added cells: what they hear, that nothing else reaches them, that the rest is untouched."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import base  # first: it puts the shared code on the path

# isort: split
import given
import order
import two

TOP = 571
AT = dict(zip(two.NAMES, (1, 18, 38, 12, 25, 30), strict=True))
WAYS = base.orders("shared", "X")
NONE = np.zeros((0, 4))


def cells_and_field():
    f = order.Field(base.PHYSICS, 0, 1, TOP)
    cells = given.idle_cells(f, AT)[: 2 * given.SIZE].reshape(2, given.SIZE)
    return cells, f


def test_the_cells_have_no_place_and_excite_others():
    f = order.Field(base.PHYSICS, 0, 1, TOP)
    cells = given.idle_cells(f, AT)
    assert len(cells) > 2 * given.SIZE and cells.min() >= two.WIDTH
    assert not set(cells) & {u for first in AT.values() for u in base.zone(first)}
    assert set(cells) <= set(f.src[f.w > 0])


def test_same_cells_connections_and_strength_whatever_they_hear():
    cells, _ = cells_and_field()
    kinds = [given.wires(f"{k}_shared", cells, WAYS, AT) for k in ("pair", "now", "before")]
    for rows in kinds:
        ears = rows[rows[:, 0] < two.WIDTH]
        assert np.isclose(ears[:, 2].sum(), 16 * 8 * given.EAR)
        out = rows[rows[:, 0] >= two.WIDTH]
        assert np.array_equal(out, kinds[0][kinds[0][:, 0] >= two.WIDTH])
    pair, now, before = ({int(s) for s in rows[:, 0] if s < two.WIDTH} for rows in kinds)
    assert now == set(range(AT["M"], AT["M"] + two.SIZE))
    assert before == {r for p in "AC" for r in range(AT[p], AT[p] + two.SIZE)}
    assert pair == now | before


def test_only_the_added_connections_reach_the_cells_and_the_rest_stays():
    cells, plain = cells_and_field()
    added = given.wires("pair_shared", cells, WAYS, AT)
    f = given.Given(5, TOP, None, NONE, added).field
    mine = np.isin(f.src, cells) | np.isin(f.dst, cells)
    left = sorted(zip(f.src[mine], f.dst[mine], f.w[mine], strict=True))
    want = sorted((int(s), int(t), w) for s, t, w, _ in added)
    assert [x for x in left if x[2] != 0] == want
    was = np.isin(plain.src, cells) | np.isin(plain.dst, cells)
    rest = zip(f.src[~mine], f.dst[~mine], f.w[~mine], strict=True)
    assert list(rest) == list(zip(plain.src[~was], plain.dst[~was], plain.w[~was], strict=True))


def test_a_set_fires_most_after_its_own_way_in():
    cells, _ = cells_and_field()
    f = given.Given(5, TOP, None, NONE, given.wires("pair_shared", cells, WAYS, AT))
    share = np.zeros((3, 2))
    for row in f.read([(base.stroke(p, AT), None) for p in ("AM", "CM", "M")]):
        for k, (t, u) in enumerate(row):
            on = base.fired(t, u, base.GAP * (k < 2), base.GAP * (k < 2) + 20)
            share[k] += [on[c].mean() / order.BRANCHES for c in cells]
    assert share[0, 0] > share[0, 1] + 0.3 and share[1, 1] > share[1, 0] + 0.3
    assert share[2].max() < min(share[0, 0], share[1, 1])


def test_an_old_connection_between_the_same_units_does_not_change_the_given_strength():
    cells, plain = cells_and_field()
    up = [(int(s), int(t)) for s, t, w in zip(plain.src, plain.dst, plain.w, strict=True) if w > 0]
    places = [r for p in "ACM" for r in range(AT[p], AT[p] + two.SIZE)]
    idle = given.idle_cells(plain, AT)
    heard = [u for u in idle if any((r, u) in up for r in places)]
    cells = np.array([*heard, *np.setdiff1d(idle, heard)][: 2 * given.SIZE]).reshape(2, -1)
    added = given.wires("pair_shared", cells, WAYS, AT)
    assert {(int(s), int(t)) for s, t in added[:, :2]} & set(up)
    f = given.Given(5, TOP, dict.fromkeys(up, 2.0), NONE, added).field
    mine = (np.isin(f.src, cells) | np.isin(f.dst, cells)) & (f.w != 0)
    left = sorted(zip(f.src[mine], f.dst[mine], f.w[mine], strict=True))
    assert left == sorted((int(s), int(t), w) for s, t, w, _ in added)
