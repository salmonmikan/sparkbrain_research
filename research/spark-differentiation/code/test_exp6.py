"""Checks for experiment 6 of spark-differentiation."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from exp5 import members, wiring  # noqa: E402
from exp6 import CASES, FIELDS, LIVES, YOUNG, Raw, numbers, swap  # noqa: E402
from field import Field  # noqa: E402
from run import ARMS  # noqa: E402

SIGN = {"L": 1.0, "R": -1.0}


def trunk() -> Field:
    """A field in which the elder have lived for 20 seconds."""
    w = wiring(311)
    f = Field(w, 3, 60_000, ARMS["both"])
    f.mute(members(w)["young"])
    for _ in range(40):
        f.poke(range(5))
        f.run(500)
    return f


def test_the_swap_does_to_each_field_what_it_says():
    old = trunk()
    w, before = old.net, old.state()
    g = members(w)
    of = {k: np.isin(w.src, u) | np.isin(w.dst, u) for k, u in g.items() if k != "old"}
    rest, use = ~(of["elder"] | of["young"]), old.use()
    fired = {}
    for field in FIELDS:
        f = old.clone()
        swap(f, field, g)
        s = f.state()
        assert np.array_equal(s.w[rest], before.w[rest])
        assert np.array_equal(s.w[of["elder"]],
                              before.w[of["elder"]] if field == "both" else 0 * s.w[of["elder"]])
        if field != "gone":
            assert np.array_equal(s.w[of["young"]], w.w[of["young"]])
            assert np.array_equal(s.base[g["young"]], w.base[g["young"]])
        out = np.isin(w.src, g["young"])
        assert np.array_equal(f.use()[~out], use[~out])
        assert (f.use()[out] > 0).all() if field == "guarded" else (f.use()[out] == 0).all()
        f.poke(range(5))
        n = f.run(5000)
        fired[field] = {k: n[g[k]].sum() > 0 for k in ("elder", "young")}
        if field != "both":
            assert f.state().w[of["elder"]].sum() == 0
    assert fired == {"both": {"elder": True, "young": True},
                     "replace": {"elder": False, "young": True},
                     "guarded": {"elder": False, "young": True},
                     "gone": {"elder": False, "young": False}}  # fmt: skip


def test_setting_the_use_back_changes_nothing():
    f = trunk()
    a, b = f.clone(), f.clone()
    b.use(b.use())
    assert np.array_equal(a.run(5000), b.run(5000))
    assert np.array_equal(a.state().w, b.state().w)


def made_up(share: dict[str, tuple[float, float]]) -> Raw:
    """Lives whose young keep this much of the mark of the first and second experience."""
    rng, t, s = np.random.default_rng(1), 4, 6
    own, mark = rng.standard_normal((2, t, 1, 1, 1, 8, 6))
    raw = {"unit": np.ones((t, s, 2, 6)), "wire_start": np.ones((t, s, 2, 3)),
           "meta_start": np.ones((t, s, 2, 2))}  # fmt: skip

    def lives(a: float, b: float, names: tuple[str, ...]) -> tuple[np.ndarray, np.ndarray]:
        d = np.array([a * SIGN[x[0]] + b * SIGN[x[-1]] for x in names])
        x = own + 0.3 * d[None, None, :, None, None, None] * mark
        cut = np.array([[100, 100, 80 - 10 * v, 80 + 10 * v, 0, 0, 0, 0] for v in d])
        full = (t, s, len(d), 2, 8, 6)
        return (np.broadcast_to(x, full) + 0.05 * rng.standard_normal(full),
                np.broadcast_to(cut, (t, s, *cut.shape)))  # fmt: skip

    raw["roles_start"], raw["cut_start"] = lives(1, 0, ("L", "R"))
    for case in CASES:
        for k, g in enumerate(FIELDS):
            tag = f"{g}_{case}"
            raw[f"meta_{tag}"] = np.ones((t, s, 4, 2))
            raw[f"cut_twins_{tag}"] = np.full((t, s, 4, 8), 100.0 - 10 * k)
            if g in YOUNG:
                raw[f"roles_{tag}"], raw[f"cut_{tag}"] = lives(*share[g], LIVES)
                raw[f"wire_{tag}"] = np.full((t, s, 4, 3), 1.0 + k)
                raw[f"room_{tag}"] = np.ones((t, s, 4, 2))
        for g in ("beside", "elder"):
            raw[f"cut_{g}_both_{case}"] = lives(1, 0, LIVES)[1]
    return raw


def test_numbers_read_back_what_was_put_in():
    share = {"both": (0.75, 0.25), "replace": (0.0, 1.0), "guarded": (0.5, 0.5)}
    m = numbers(made_up(share))[1]
    for g, (a, b) in share.items():
        assert m[f"first_decides_{g}_after_10"] == pytest.approx(a, abs=0.05)
        assert m[f"mark_in_second_{g}_after_10"] == pytest.approx(b, abs=0.08)
        assert m[f"leans_first_{g}_after_10"] == pytest.approx(0.2 * a)
        assert m[f"leans_second_{g}_after_10"] == pytest.approx(0.2 * b)
        assert m[f"lost_{g}_after_10"] == pytest.approx(0.2)
    assert m["leans_start"] == pytest.approx(0.2)
    assert m["out_replace_minus_both_after_2"] == pytest.approx(1)
    assert m["answer_replace_minus_gone_after_2"] == pytest.approx(0.2)
