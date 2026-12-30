"""The time without input is the one of spontaneous-recall, learning from one's own spikes given
from outside is learning, and the broken-up firing is the same firing."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import keep
from keep import order, recall

TOP, PHYSICS, MS = 34, order.FieldPhysics(inhibition=2.0), 4000


@pytest.fixture(scope="module")
def lived():
    keep.install()
    live, *_ = keep.teach(3, "LMR", TOP, PHYSICS, MS)
    start = live.t
    return live, start, *keep.own_spikes(live, MS)


def test_own_spikes_heard_again_teach_the_same(lived):
    live, _, t, u = lived
    same, *_ = keep.teach(3, "LMR", TOP, PHYSICS, MS)
    before = same._get()[0]
    keep.hear(same, t, u, MS // 2)  # in two parts, as life() does
    late = t > same.t
    keep.hear(same, t[late], u[late], MS // 2)
    assert np.array_equal(same._get()[0], live._get()[0])
    assert not np.array_equal(before, live._get()[0])
    assert same.counts.sum() == 0  # the field itself stays silent


def test_nothing_heard_only_fades():
    live, *_ = keep.teach(3, "LMR", TOP, PHYSICS, MS)
    before, use, *_ = live._get()
    keep.hear(live, np.zeros(0), np.zeros(0, np.int32), MS)
    r = order.RULE
    fades = before * np.exp(-MS / (r.tau_ms * (1 + r.hold * use)))
    assert np.allclose(live._get()[0], fades, rtol=1e-9, atol=1e-12)


def test_same_life_as_spontaneous_recall(lived):
    live, *_ = lived
    code = Path(recall.__file__)
    script = f"""
import sys; sys.path.insert(0, {str(code.parent)!r})
import recall, numpy as np
live, _, _ = recall.teach(3, "LMR", {TOP}, recall.order.FieldPhysics(inhibition=2.0), {MS})
live.run({MS}); np.save(sys.argv[1], live._get()[0])
"""
    import subprocess
    import tempfile

    with tempfile.TemporaryDirectory() as d:
        subprocess.run([sys.executable, "-c", script, f"{d}/w.npy"], check=True)
        assert np.array_equal(np.load(f"{d}/w.npy"), live._get()[0])


def test_jumbled_is_the_same_firing(lived):
    _, start, t, u = lived
    owner = np.repeat(np.arange(-1, 7), 16)
    t2, u2 = keep.jumble(t, u, owner, start, MS, np.random.default_rng(1))
    assert np.array_equal(np.sort(u), np.sort(u2)) and (np.diff(t2) >= 0).all()
    assert t2.min() >= start and t2.max() <= start + MS
    a, b = (np.sort(x[np.isin(y, np.flatnonzero(owner == 2))]) for x, y in ((t, u), (t2, u2)))
    gaps = [np.diff(np.r_[x, x[0] + MS]) for x in (a, b)]
    assert np.allclose(np.sort(gaps[0]), np.sort(gaps[1]), atol=1e-6)  # within one Assembly


def test_windows_and_scatter():
    first, second, third = (np.array(x) for x in ([100, 600], [140, 900], [180, 940]))
    runs = keep.run_windows(first, second, third)
    assert runs == [(80, 220)] and recall.runs(first, second, third) == 1
    owner = np.array([0, 1, 2, -1])
    t = np.array([50.0, 100, 101, 140, 180, 181, 400, 600, 700, 701])
    u = np.array([3, 0, 0, 1, 2, 2, 0, 0, 1, 1])
    rng = np.random.default_rng(0)
    for whole in (False, True):
        t2, u2, count = keep.scatter(t, u, owner, 0, 1000, runs, whole, rng)
        assert count == 5 and sorted(u2) == sorted(u) and (np.diff(t2) >= 0).all()
        assert not ((t2 >= 80) & (t2 < 220)).any()
        assert np.isclose(np.diff(t2[u2 == 0]), 1).any()  # a burst moves as one
        at = [set(t2[u2 == j]) - {400, 600, 700, 701} for j in range(3)]
        a, b, c = (min(x) for x in at)
        assert ((b - a, c - a) == (40, 80)) == whole  # and with whole, so does the run


def test_touching_runs_share_the_time_between():
    x = np.array([100, 190])
    assert keep.run_windows(x, x + 40, x + 80) == [(80, 185), (185, 310)]


def test_onsets_in_parts_are_the_same(lived, monkeypatch):
    _, start, t, u = lived
    groups = [np.arange(16 * j, 16 * j + 16) for j in range(1, 4)]
    whole = keep.onsets(t - start, u, MS, groups)
    monkeypatch.setattr(keep, "PART_MS", 700)
    parts = keep.onsets(t - start, u, MS, groups)
    assert sum(map(len, whole)) > 5
    assert all(np.array_equal(a, b) for a, b in zip(whole, parts, strict=True))
