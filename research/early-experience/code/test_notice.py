"""Checks for experiment 6 of early-experience: noticing, the births, and made-up lives."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import notice  # noqa: E402
from notice import (  # noqa: E402
    ARM_NAMES,
    BORN,
    LIVES,
    LONG,
    ONE,
    PAUSE,
    SPAN,
    TIMES,
    TURN,
    N,
    Notice,
    allowed,
    cells,
    life,
    lives,
    load,
    moments,
    numbers,
    pokes,
    save,
    shift,
    wiring,
)


def test_a_change_is_noticed_and_more_of_the_same_is_not() -> None:
    rng, see = np.random.default_rng(1), Notice(40)
    left = np.r_[np.ones(20), np.zeros(20)]
    even = [see(rng.poisson(0.5, 40))[1] for _ in range(400)]
    turned = [see(rng.poisson(left))[1] for _ in range(60)]
    assert np.mean(even[100:]) < 0.1 and np.mean(turned[20:]) > 0.9


def test_births_are_allowed_at_one_distance_after_the_first_experience() -> None:
    for t in range(41, 51):
        at, order = allowed(t)
        assert at[0] >= LONG and at[-1] < LONG + SPAN and set(np.diff(at)) <= {93, 94}
        assert sorted(order) == list(range(BORN))


def test_shifted_births_keep_their_distances() -> None:
    at = np.array([LONG, LONG + 5, LONG + 700, -1])
    got = shift(41, at)
    assert got[3] == -1 and (got[:3] >= LONG).all() and (got[:3] < LONG + SPAN).all()
    assert ((got[1:3] - got[0]) % SPAN).tolist() == [5, 700]


def test_moments_count_every_birth_once() -> None:
    at = np.array([[LONG, LONG + PAUSE, LONG + PAUSE + 80, 2 * TURN + LONG, TURN - 1, -1]])
    assert at[0, 4] == LONG + PAUSE - 1
    assert moments(at).tolist() == [5, 2, 0, 1, 1, 1, 0]


def test_nothing_is_born_after_the_last_experience(monkeypatch: Any) -> None:
    """Even when all are left and the field finds everything unusual."""
    monkeypatch.setattr(notice, "LATER", 0)
    monkeypatch.setattr(notice, "LONG", 4)
    monkeypatch.setattr(notice, "TURN", 6)
    monkeypatch.setattr(notice, "SPAN", 6)
    monkeypatch.setattr(notice, "pokes", lambda noise, k, right: pokes(noise, k, right)[:6])
    one = notice.Life(wiring(41), 3, 2, None, 41)
    one.since[:], one.unusual = 0, True
    one.notice = lambda answer: (1.0, True)  # type: ignore[assignment]
    one.turn(0, 0)
    one.turn(1, 1)
    assert sorted(one.when[one.when >= 0]) == list(range(10))


def test_noticed_births_replayed_are_the_same_life(monkeypatch: Any) -> None:
    """A life with its own births given from outside is that life; none comes too early."""
    monkeypatch.setattr(notice, "LATER", 0)
    w = wiring(41)
    x, y, at, far = life(w, 3, (0, 1), None, 41)
    since, order = allowed(41)
    born = at[order]
    assert (born[born >= 0] >= since[: (born >= 0).sum()]).all() and (at >= 0).any()
    a, b, again, _ = life(w, 3, (0, 1), at, 41)
    assert np.array_equal(x, a) and np.array_equal(y, b) and np.array_equal(at, again)
    assert len(far) == 2 * TURN and len(pokes(3, 1, 0)) == TURN


def test_lives_that_share_their_beginning_are_the_same_lives(monkeypatch: Any) -> None:
    monkeypatch.setattr(notice, "LATER", 0)
    monkeypatch.setattr(notice, "pokes", lambda *a: pokes(*a)[200:300])
    monkeypatch.setattr(notice, "allowed", lambda t: (np.arange(BORN) * 9, np.arange(BORN)))
    w, rows = wiring(41), np.array([[0, 1, 1], [0, 0, 1], [0, 1, 0]])
    together = lives(w, 3, rows, None, 41)
    assert (together[0][2] >= 0).any()
    for row, got in zip(rows, together, strict=True):
        alone = life(w, 3, row, None, 41)
        assert all(np.array_equal(a, b) for a, b in zip(alone, got, strict=True))


def test_made_up_lives_come_back(tmp_path: Path) -> None:
    rng = np.random.default_rng(5)
    raw: dict[str, Any] = {"wirings": [41, 52], "seeds": [1, 2, 3], "lives": {}}
    much = {"one": [1.0], "none": [0.9, 0, 0, 0], "steady": [0.9, 0.4, 0.4, 0.4],
            "regular": [0.8, 0.2, 0.2, 0.2], "noticed": [0.9, 0.3, 0.3, 0.3],
            "shifted": [0.9, 0.1, 0.1, 0.1]}  # fmt: skip
    for t in raw["wirings"]:
        w = wiring(t)
        n = len(w.in_idx)
        sign, in_role = rng.choice([-1.0, 1.0], (4, n)), rng.choice([-1.0, 1.0], (4, 130, N))
        for s in raw["seeds"]:
            for arm in ("one", *ARM_NAMES):
                rows = ONE if arm == "one" else LIVES
                way = np.where(rows == 0, 0.5, -0.5) * np.sqrt(much[arm])
                x = way @ sign[: rows.shape[1]] * (w.dst[w.in_idx] < w.n_grid)
                y = np.einsum("lk,kun->lun", way, in_role[: rows.shape[1]])
                x, y = (v + rng.normal(0, 0.01, v.shape) for v in (x, y))
                at = np.full((len(rows), BORN), LONG if arm == "regular" else TURN)
                raw["lives"][t, s, arm] = (x, y, at)
    save(tmp_path / "x.npz", raw)
    _, m = numbers(load(tmp_path / "x.npz"))
    for arm in ARM_NAMES:
        for k in range(TIMES):
            assert np.isclose(m[f"links_{arm}_{k + 1}"], much[arm][k], atol=0.02), (
                arm,
                k,
                m[f"links_{arm}_{k + 1}"],
            )
    assert np.isclose(m["links_noticed_over_steady"], 0.75, atol=0.02)
    assert m["in_rest_regular"] == 1 and m["in_rest_noticed"] == 0
    assert m["line_2_more_than_regular"] and m["line_3_more_than_shifted"]


def test_a_unit_counts_in_whichever_experience_it_was_born() -> None:
    """Units that lean the way they do in ``steady``, born before other experiences and in every
    life before another one, are still counted whole; half as much counts half."""
    rng, w = np.random.default_rng(6), wiring(41)
    unit = w.dst[w.in_idx] - w.n_grid
    way = rng.normal(0, 1, len(unit)) * (unit >= 0)
    side = np.where(LIVES == 0, 0.5, -0.5)

    def made(turn: np.ndarray, much: float) -> np.ndarray:  # turn: seeds x lives x units
        out = np.zeros((3, len(LIVES), len(unit)))
        for s in range(3):
            for n in range(len(LIVES)):
                held = side[n, turn[s, n]]  # of every newborn
                out[s, n] = much * way * np.append(held, 0)[np.where(unit >= 0, unit, BORN)]
        return out + rng.normal(0, 0.01, out.shape)

    own = np.tile(1 + np.arange(BORN) // 6, (3, len(LIVES), 1))
    late = np.full((3, len(LIVES), BORN), 3)
    drawn = np.repeat(rng.integers(1, TIMES, (3, 1, BORN)), len(LIVES), 1)
    got = cells(w, {"steady": made(own, 1), "a": made(late, 1), "b": made(drawn, 0.5)})
    worth = {a: v[:TIMES] / v[TIMES] for a, v in got.items()}
    assert np.allclose(worth["steady"][0], 0, atol=0.1) and np.isclose(
        worth["steady"].sum(), 18, atol=0.2)  # fmt: skip
    assert np.allclose(worth["a"], [0, 0, 0, 18], atol=0.2)
    assert np.isclose(worth["b"].sum(), 9, atol=0.2)
