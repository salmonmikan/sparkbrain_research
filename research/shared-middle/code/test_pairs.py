"""The recruited cells: what they hear and pass on, and that without them nothing changes."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import base  # first: it puts the shared code on the path

# isort: split
import given
import made
import order
import pairs
import two

TOP = 571
AT = dict(zip(two.NAMES, (1, 18, 38, 12, 25, 30), strict=True))
WAYS = base.orders("shared", "X")
TAUGHT = [base.stroke("".join(w), AT) for w in WAYS]


def recruited(kind: str, turns, monkeypatch):
    seen = []
    recruit = pairs.Sets.recruit

    def spy(self, now, old, gap):
        before = len(self.sets)
        recruit(self, now, old, gap)
        if len(self.sets) > before:
            live = self.live
            seen.append((now, old, gap, self.sets[-1], live.t, live))

    monkeypatch.setattr(pairs.Sets, "recruit", spy)
    got = pairs.teach(4, TOP, [TAUGHT[k] for k in turns], pairs.Pairs(kind))
    return got, seen


def test_without_recruiting_it_is_the_same_teaching():
    taught = [TAUGHT[k] for k in base.turns(4)]
    learned, new = base.teach(4, TOP, taught)
    got = pairs.teach(4, TOP, taught, pairs.Pairs("none"))
    assert got[0] == learned and np.array_equal(got[1], new)
    assert not len(got[2]) and not len(got[3])


@pytest.mark.parametrize("kind", ["pair", "now"])
def test_a_set_hears_what_the_rule_says(kind, monkeypatch):
    (_, new, cells, whence), seen = recruited(kind, base.turns(4), monkeypatch)
    assert len(cells) == len(seen) == len(whence) > 1
    assert len(np.unique(cells)) == cells.size and cells.min() >= two.WIDTH
    for (now, old, gap, units, *_), row in zip(seen, cells, strict=True):
        assert gap == base.GAP and np.array_equal(units, row)
        ears = new[np.isin(new[:, 1], row)]
        fast, slow = (ears[np.isclose(ears[:, 3], ms)] for ms in (3, 3 + gap))
        assert set(fast[:, 0]) <= set(now) and set(slow[:, 0]) <= set(old)
        assert len(fast) + len(slow) == len(ears) and bool(len(slow)) == (kind == "pair")


def test_a_poke_that_is_not_the_first_is_heard(monkeypatch):
    """A poke at ms 40 fires in the step that ends then; an earlier version missed that step."""
    heard = []
    came_in = pairs.Sets.came_in

    def spy(self, t, poked):
        came_in(self, t, poked)
        heard.append((len(heard) % 3, len(self.before[1])))

    monkeypatch.setattr(pairs.Sets, "came_in", spy)
    pairs.teach(4, TOP, [TAUGHT[k] for k in base.turns(4)], pairs.Pairs("pair"))
    share = [np.mean([n for i, n in heard if i == k]) / two.SIZE for k in range(3)]
    assert min(share) > 0.3


def test_where_a_set_came_from():
    m, a, c, b = (AT[p] for p in "MACB")
    whence = np.array([[a, m], [c + 1, m + 3], [m, b], [b, a]])
    assert made.origin(whence, WAYS, AT).tolist() == [[0, 1], [1, 1], [0, 2], [-1, -1]]


def test_placed_cells_start_with_the_given_connections():
    ref = order.Field(base.PHYSICS, 0, 1, TOP)
    cells = given.idle_cells(ref, AT)[:16].reshape(2, 8)
    rows = given.wires("pair", cells, WAYS, AT)
    _, new, got, whence = pairs.teach(4, TOP, [], pairs.Pairs("placed"), rows)
    assert np.array_equal(got, cells)
    mine = new[np.isin(new[:, 0], cells) | np.isin(new[:, 1], cells)]
    first = set(zip(ref.src[ref.w > 0].tolist(), ref.dst[ref.w > 0].tolist(), strict=True))
    inhibits = set(ref.src[ref.w < 0].tolist())  # they grow no connections
    wanted = {(int(x), int(y)) for x, y in rows[:, :2]}
    could = {(x, y) for x, y in wanted if x not in inhibits}
    assert {(int(x), int(y)) for x, y in mine[:, :2]} == could - first  # see sim_tie
    assert len(could & first) < 0.05 * len(wanted)
    assert made.origin(whence, WAYS, AT).tolist() == [[0, 1], [1, 1]]
