"""Checks for experiment 7 of spark-differentiation."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from exp5 import members  # noqa: E402
from exp7 import CASES, FIELDS, SIGN, Raw, groups, numbers, swap  # noqa: E402
from test_exp6 import trunk  # noqa: E402


def test_the_fields_differ_only_in_the_young_and_their_guard():
    old = trunk()
    w, before, use = old.net, old.state(), old.use()
    g = members(w)
    young = np.isin(w.src, g["young"]) | np.isin(w.dst, g["young"])
    out = np.isin(w.src, g["young"])
    fired = {}
    for field in FIELDS:
        f = old.clone()
        swap(f, field, g)
        s = f.state()
        assert np.array_equal(s.w[~young], before.w[~young])  # the elder keep what they have
        assert np.array_equal(f.use()[~out], use[~out])
        assert (f.use()[out] > 0).all() if field == "kept" else (f.use()[out] == 0).all()
        if field != "none":
            assert np.array_equal(s.w[young], w.w[young])
        f.poke(range(5))
        n = f.run(5000)
        fired[field] = {k: n[g[k]].sum() > 0 for k in ("elder", "young")}
    assert fired == {"none": {"elder": True, "young": False},
                     "both": {"elder": True, "young": True},
                     "kept": {"elder": True, "young": True}}  # fmt: skip


def made_up(share: dict[tuple[str, str], tuple[float, float]]) -> Raw:
    """Lives in which a group of a field holds this much of the first and second experience."""
    rng, t, s = np.random.default_rng(1), 4, 6
    first, second = SIGN["first"], SIGN["second"]
    raw = {"meta_start": np.ones((t, s, 2, 2))}

    def cut(d: np.ndarray, size: float) -> np.ndarray:
        one = np.array([[100 + 5 * v, 100 - 5 * v, 100 - size - 5 * v, 100 - size + 5 * v,
                         0, 0, 0, 0] for v in d])  # fmt: skip
        return np.broadcast_to(one, (t, s, *one.shape))

    for k in ("old", "elder", "young"):
        own, mark = rng.standard_normal((2, t, 1, 1, 1, 8, 6))

        def lives(d: np.ndarray, own: np.ndarray = own, mark: np.ndarray = mark) -> np.ndarray:
            x = own + 0.3 * d[None, None, :, None, None, None] * mark
            full = (t, s, len(d), 2, 8, 6)
            return np.broadcast_to(x, full) + 0.02 * rng.standard_normal(full)

        raw[f"roles_{k}_start"] = lives(np.array([1.0, -1.0]))
        for case in CASES:
            for field in FIELDS:
                if k not in groups(field):
                    continue
                tag, (a, b) = f"{k}_{field}_{case}", share.get((k, field), (0.5, 0.5))
                raw[f"roles_{tag}"] = lives(a * first + b * second)
                if k == "old":
                    raw[f"cut_twins_{field}_{case}"] = cut(a * first + b * second, 30)
                    raw[f"meta_{field}_{case}"] = np.ones((t, s, 4, 2))
                    continue
                raw[f"wire_{tag}"] = np.full((t, s, 4, 4), 2.0 if field == "kept" else 1.0)
                raw[f"cut_{tag}"] = cut(a * first + b * second, 10)
                raw[f"cut_{k}_alone_{field}_{case}"] = cut(a * first + b * second, 20)
    return raw


def test_numbers_read_back_what_was_put_in():
    share = {("elder", "kept"): (0.8, 0.0), ("young", "kept"): (0.1, 0.6), ("old", "none"): (1, 0)}
    m = numbers(made_up(share))[1]
    # a loss is 10 of 100, and tilts by 10 per unit of experience to each side of it
    assert m["lost_elder_kept_after_10"] == pytest.approx(0.1)
    assert m["leans_first_elder_kept_after_10"] == pytest.approx(0.2 * 0.8)
    assert m["leans_second_young_kept_after_10"] == pytest.approx(0.2 * 0.6)
    assert m["turn_young_kept_after_10"] == pytest.approx(0.2 * (0.1 - 0.6))
    assert m["split_kept_after_10"] == pytest.approx(0.2 * (0.8 + 0.5))
    assert m["split_both_after_10"] == pytest.approx(0)
    assert m["bias_first_none_after_10"] == pytest.approx(0.1)
    assert m["bias_first_kept_minus_none_after_10"] == pytest.approx(-0.05)
    assert m["mark_in_first_elder_kept_after_10"] == pytest.approx(0.8, abs=0.08)
    assert m["mark_in_first_old_none_after_10"] == pytest.approx(1, abs=0.08)
    assert m["out_young_kept_minus_both_after_10"] == pytest.approx(1)
    for k in ("S1", "S2", "S3", "S4", "S5"):
        assert any(m[x] == 1 for x in m if x.startswith(f"line_{k}_"))
