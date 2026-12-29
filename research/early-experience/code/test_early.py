"""Checks for experiment 1 of early-experience: made-up marks with a known answer."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from early import (  # noqa: E402
    ARM_NAMES,
    LOOKS,
    PARTS,
    State,
    grams,
    grams_of_lives,
    level,
    load,
    mark,
    net,
    numbers,
    one_field,
    save,
    totals,
    waited,
)

SEEDS, REPEATS = [1, 2, 3], 4
SMALL = {"young": 1.0, "quiet8": 0.5, "even8": 0.0}


def made_up(arms: dict[str, float], common: float = 0.0, noise: float = 1.0) -> dict[str, Any]:
    """Every field has a mark of this size; ``common`` is the part all fields share."""
    rng = np.random.default_rng(3)
    raw: dict[str, Any] = {"wirings": [1, 2, 3, 4], "seeds": SEEDS, "repeats": REPEATS,
                           "arms": list(arms), "gram": {}, "spread": {}, "start": {},
                           "lives": {}}  # fmt: skip
    for t in raw["wirings"]:
        for arm, size in arms.items():
            for look in LOOKS:
                fields = []
                for _ in SEEDS:
                    d = []
                    for k in range(len(PARTS)):
                        shared = np.random.default_rng([t, k]).standard_normal(3000)
                        own = rng.standard_normal(3000)
                        true = size * (common**0.5 * shared + (1 - common) ** 0.5 * own)
                        d.append(true + noise * rng.standard_normal((REPEATS, 3000)))
                    fields.append({(arm, look): {"d": d}})
                raw["gram"][t, arm, look] = grams(fields, arm, look)
                raw["spread"][t, arm, look] = np.ones(len(PARTS))
            raw["start"][t, arm] = np.ones(3)
    return raw


def test_the_size_of_a_mark_comes_back_and_noise_adds_nothing() -> None:
    _, m = numbers(made_up(SMALL))
    for what in ("links", "links_raw", "roles"):
        assert m[f"{what}_later_quiet8"] == pytest.approx(0.25, abs=0.04)
        assert m[f"{what}_later_even8"] == pytest.approx(0.0, abs=0.04)
        assert m[f"{what}_kept_young"] == pytest.approx(1.0, abs=0.06)
        assert m[f"{what}_later_even8_minus_quiet8"] == pytest.approx(-0.25, abs=0.05)


def test_a_mark_of_one_field_only_is_not_counted_as_shared() -> None:
    raw = made_up({"young": 1.0}, common=0.0)
    gram = raw["gram"][1, "young", "end"]
    assert mark(gram, REPEATS)[0] == pytest.approx(1.0, abs=0.15)
    assert mark(gram, REPEATS, own=False)[0] == pytest.approx(0.0, abs=0.08)
    gram = made_up({"young": 1.0}, common=1.0)["gram"][1, "young", "end"]
    assert mark(gram, REPEATS, own=False)[0] == pytest.approx(1.0, abs=0.15)


def test_the_raw_file_gives_the_same_numbers(tmp_path: Path) -> None:
    raw = made_up(dict.fromkeys(ARM_NAMES, 1.0))
    save(tmp_path / "raw.npz", raw)
    a, b = numbers(raw)[1], numbers(load(tmp_path / "raw.npz"))[1]
    assert a.keys() == b.keys()
    assert all(a[k] == pytest.approx(b[k]) for k in a)
    assert a["line_A1_quiet_wait_leaves_less"] == 0


def test_every_line_can_pass() -> None:
    """Also the later half of a line that is only looked at when the first half holds."""
    size = dict.fromkeys(ARM_NAMES, 0.1) | {"young": 1.0, "quiet2": 0.6, "even2": 0.6}
    m = numbers(made_up(size | {"even8_unused": 0.5}, noise=0.3))[1]
    lines = {k: v for k, v in m.items() if k.startswith("line_")}
    assert len(lines) == 18
    assert all(v == (0 if "no_difference" in k else 1) for k, v in lines.items()), lines


def test_level_keeps_the_pattern_and_takes_the_level() -> None:
    w = net(41)
    rng = np.random.default_rng(0)
    a = State(w.w * rng.uniform(0.1, 1, len(w.w)), w.base * 0.3, np.ones(w.n))
    like = State(w.w.copy(), w.base.copy(), np.ones(w.n))
    out = level(w, a, like)
    assert totals(w, out.w) == pytest.approx(totals(w, like.w))
    assert np.array_equal(out.base, like.base)
    u = int(np.argmax(np.diff(w.in_ptr)))
    j = w.in_idx[w.in_ptr[u] : w.in_ptr[u + 1]]
    assert out.w[j] / out.w[j].sum() == pytest.approx(a.w[j] / a.w[j].sum())
    rest = np.setdiff1d(np.arange(len(w.w)), w.in_idx)
    assert np.array_equal(out.w[rest], a.w[rest])  # inhibition is left alone


def test_the_waits_differ_as_named() -> None:
    w = net(41)
    s = waited(w, 1, ARM_NAMES)
    assert s["young"][1].max() == 0 or s["young"][1].max() < s["even8"][1].max()
    assert s["even8_unused"][1].max() == 0
    assert np.array_equal(s["even8_unused"][0].w, s["even8"][0].w)
    assert totals(w, s["quiet8"][0].w).sum() < 0.6 * totals(w, s["young"][0].w).sum()
    assert np.array_equal(s["young_weak"][0].base, s["quiet8"][0].base)


def test_one_field_is_the_same_twice() -> None:
    job = (41, 1, 1, ("young",))
    a, b = one_field(job)[2], one_field(job)[2]
    for look in LOOKS:
        x, y = a["young", look]["d"], b["young", look]["d"]
        assert all(np.array_equal(p, q) for p, q in zip(x, y, strict=True))
        assert np.abs(x[0]).max() > 0


def test_single_lives_give_the_same_marks() -> None:
    field = one_field((41, 1, 1, ("young",)))[2]
    for look in LOOKS:
        kept = field["young", look]["lives"]
        assert kept.shape[:2] == (1, 2)
        again, first = grams_of_lives(net(41), kept), grams([field], "young", look)
        assert again == pytest.approx(first, rel=0.02)
