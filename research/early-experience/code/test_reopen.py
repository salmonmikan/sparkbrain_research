"""Checks for experiment 3 of early-experience: made-up marks with a known answer."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from reopen import (  # noqa: E402
    ARM_NAMES,
    LIVED,
    WITH_BORN,
    N,
    changed,
    differences,
    load,
    marks,
    numbers,
    one_field,
    part_of,
    save,
    trunk,
    wiring,
)


def made_up(second: dict[str, float], first: dict[str, float], taken: float) -> dict[str, Any]:
    rng = np.random.default_rng(3)
    raw: dict[str, Any] = {"wirings": list(range(1, 13)), "seeds": [1], "repeats": 3,
                           "arms": list(ARM_NAMES), "marks": {}}  # fmt: skip
    for t in raw["wirings"]:
        for a in ARM_NAMES:
            much, own = second.get(a, 1.0), 1.0 if a == "young_born" else taken
            links = np.array([0.8 * much, own, 0.2 * much]) * rng.uniform(0.95, 1.05)
            here = {"links_second": links, "roles_second": np.full(N, much),
                    "roles_born_second": np.full(N, own), "start": np.ones(2),
                    "spread": np.ones(N), "answer": np.ones(())}  # fmt: skip
            if a in LIVED:
                kept = first.get(a, 1.0)
                here |= {"links_first": np.array([kept, 9.0, 0.0]) * rng.uniform(0.95, 1.05),
                         "roles_first": np.full(N, kept)}  # fmt: skip
            raw["marks"] |= {(t, a, k): v for k, v in here.items()}
    return raw


def test_the_made_up_marks_come_back_and_the_lines_follow(tmp_path: Path) -> None:
    second = {"closed": 0.1, "unused": 0.1, "half": 0.4, "fresh": 0.9, "born": 0.7,
              "born_guarded": 0.7}  # fmt: skip
    raw = made_up(second, {"half": 0.7, "fresh": 0.1, "born": 1.0, "born_guarded": 0.9}, 0.65)
    m = numbers(raw)[1]
    for a, v in second.items():
        assert m[f"links_second_{a}"] == pytest.approx(v, abs=0.03)
    assert m["links_first_half"] == pytest.approx(0.7, abs=0.03)
    assert m["links_taken_born"] == pytest.approx(0.65, abs=0.03)
    got = {k[5:] for k, v in m.items() if k.startswith("line_") and v}
    assert "0_the_time_is_over" in got and "1_opened_unused" not in got
    assert {"1_opened_half", "2_half_open_fresh", "3b_first_lost_fresh"} <= got
    assert {"4_open_and_kept_born", "4_open_and_kept_born_guarded"} <= got
    assert "6_more_than_a_swap_born" in got
    assert not {"2_half_open_half", "4_open_and_kept_fresh", "5b_newborns_take_as_young_born"} & got
    save(tmp_path / "raw.npz", raw)
    again = numbers(load(tmp_path / "raw.npz"))[1]
    assert all(again[k] == pytest.approx(m[k]) for k in m)


def test_noise_alone_leaves_no_mark_and_a_mark_is_found() -> None:
    w, rng = wiring(41), np.random.default_rng(1)
    n = len(w.in_idx)
    both = rng.standard_normal(n)
    fields = [{"closed": {
        ("links", "second"): rng.standard_normal((1, 2, 3, n)),
        ("links", "first"): both + rng.standard_normal((1, 3, n)),
        ("roles", "second"): rng.standard_normal((N, 2, 3, 112)),
        ("roles", "first"): rng.standard_normal((N, 3, 112))}} for _ in range(6)]  # fmt: skip
    out = marks(w, fields, "closed")
    assert abs(out["links_second"].sum()) / n < 0.05
    assert out["links_first"].sum() / n == pytest.approx(1, abs=0.15)
    assert out["roles_first"].shape == (N,)


def test_what_is_done_to_a_field_is_what_its_name_says() -> None:
    w = wiring(41)
    state, use, start = trunk(w, 1, "L")
    part = part_of(w)
    assert np.bincount(part).tolist()[1:] == [16 * 12, 16 * 6]
    assert state.w[w.in_idx[part > 0]].max() == 0  # not born yet
    did = {a: changed(w, a, state, use, start) for a in LIVED}
    assert did["closed"][0] is state and did["closed"][1] is use
    assert did["unused"][0] is state and did["unused"][1].max() == 0 < use.max()
    assert np.allclose(did["half"][0].w, (state.w + start.w) / 2)
    assert np.allclose(did["fresh"][0].w, start.w)
    old, out = w.in_idx[part == 0], w.in_idx[part == 2]
    for a in ("born", "born_guarded"):
        s, u = did[a]
        assert np.array_equal(s.w[old], state.w[old]) and np.array_equal(u[old], use[old])
        assert np.array_equal(s.w[out], w.w[out])
        assert (u[out].max() > 0) == (a == "born_guarded")
    assert np.array_equal(trunk(w, 1, "L")[0].w, state.w)


def test_one_field_keeps_both_experiences() -> None:
    got = one_field((41, 1, 1, ("born", "young")))[2]
    assert got["born"]["links", "second"].shape[:3] == (1, 2, 1)
    assert got["born"]["links", "first"].shape[:2] == (1, 1)
    assert got["born"]["roles_born", "second"].shape[-1] == 16
    assert ("links", "first") not in got["young"]
    w = wiring(41)
    new = part_of(w) > 0
    assert np.abs(got["young"]["links", "second"][..., new]).max() == 0
    assert np.abs(got["born"]["links", "second"][..., new]).max() > 0
    for arm in ("born", "young"):  # and the single lives give the same differences again
        lives = [got[arm][k].astype(float) for k in ("links", "roles")]
        for k, v in differences(w, arm, *lives).items():
            assert np.allclose(v, got[arm][k], atol=1e-3)
    assert set(WITH_BORN) == {"born", "born_guarded", "young_born"}
