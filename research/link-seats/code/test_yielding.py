"""Links that carry nothing make room first; switched off, the field is today's, bit for bit."""

import ctypes as ct
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import seats
import test_seats
import yielding


@pytest.fixture
def taught(monkeypatch):
    """The small field of test_seats.py after six seconds of teaching: weights now and at birth."""
    touched = seats.touched

    def go(near, wide=1.0, by_teaching=0, step=1.0, most=0.0):
        def also(live, *a, **k):
            touched(live, *a, **k)
            if near is not None:
                live.lib.sim_near(live.ptr, ct.c_double(near))
                live.lib.sim_wide(live.ptr, ct.c_double(wide), by_teaching)
                live.lib.sim_step(live.ptr, ct.c_double(step), ct.c_double(most))

        if near is not None:
            yielding.install()
        monkeypatch.setattr(test_seats.seats, "touched", also)
        w, _, born, _ = test_seats._touched(30_000.0, True)
        return w, born

    return go


def test_off_is_todays_field(taught):
    plain, _ = taught(None)
    assert np.array_equal(taught(0.0)[0], plain)


def test_who_gives(taught):
    w0, born = taught(0.0)
    w1, _ = taught(yielding.NEAR)
    assert not np.array_equal(w0, w1)
    old = born > 0
    # what was strengthened keeps more of it, and what never was gives more
    strong = old & (w0 > yielding.NEAR * born) & (w1 > yielding.NEAR * born)
    weak = old & (w0 < born) & (w1 < born)
    assert strong.sum() > 20 and weak.sum() > 20
    assert w1[strong].sum() > w0[strong].sum()
    assert w1[weak].sum() < w0[weak].sum()


def test_a_wider_total_leaves_room(taught):
    w0, born = taught(0.0)
    w1, _ = taught(0.0, 1.5)
    old = born > 0
    assert w0[old].sum() < w1[old].sum()
    assert (w1[old] < 0.9 * born[old]).sum() < (w0[old] < 0.9 * born[old]).sum()


def test_teaching_alone_raises_the_total(taught):
    w0, _ = taught(0.0)
    assert np.array_equal(taught(0.0, 1.0, 1)[0], w0)
    raised, _ = taught(0.0, 1.5, 1)
    assert w0.sum() < raised.sum()
    # the small field does nothing at rest, so what rest would fill is seen in the try itself
    assert raised.sum() < 1.5 * w0.sum()


def test_a_bigger_step_strengthens_more(taught):
    (w0, born), (w1, _) = taught(0.0, 1.5, 1), taught(0.0, 1.5, 1, 3.0)
    assert (w0 - born)[w0 > born].sum() < (w1 - born)[w1 > born].sum()


def test_teaching_can_make_a_link_stronger_than_three_times(taught):
    w0, born = taught(0.0, 1.5, 1, 3.0)
    w1, _ = taught(0.0, 1.5, 1, 3.0, 6.0)
    old = born > 0
    assert (w0[old] / born[old]).max() <= 3 + 1e-9 < (w1[old] / born[old]).max() <= 6 + 1e-9
