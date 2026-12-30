"""Checks for experiment 14 of spark-differentiation."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from exp3 import events  # noqa: E402
from exp12 import wiring  # noqa: E402
from exp14 import BACK, CELLS, Raw, numbers, put_back  # noqa: E402
from field import Field  # noqa: E402
from run import ARMS  # noqa: E402


def made_up(out: dict[str, float]) -> Raw:
    t, s = 6, 2
    wobble = 1 + 0.01 * np.random.default_rng(4).standard_normal((t, s, 1, 1))
    raw: Raw = {}
    for cell in CELLS:
        x = np.ones((4, 4)) * 200.0
        x[:, 2:] *= 1 - out[cell] / 10
        raw[f"cut_{cell}"] = wobble * x
        raw[f"wire_{cell}"] = np.ones((t, s, 4, 2)) * out[cell] * wobble
        raw[f"meta_{cell}"] = np.ones((t, s, 4, 2))
        raw[f"birth_{cell}"] = np.ones((t, s, 2, 3))
    return raw


def test_only_the_use_brings_the_links_back():
    out = {"early": 1.0, "late": 0.6, "use": 0.98, "weight": 0.6, "threshold": 0.6, "all": 1.0}
    out["worn"] = 0.6
    m = numbers(made_up(out))[1]
    assert m["line_A_out_old_field_takes"] and m["line_A_whole_old_field_takes"]
    assert m["line_W_out_worn_takes"] and m["line_W_whole_worn_takes"]
    for cell in ("use", "all"):
        assert m[f"line_B_out_{cell}_brings_back"] and m[f"line_F_out_{cell}_all_the_way"]
    for cell in ("weight", "threshold"):
        assert not m[f"line_B_out_{cell}_brings_back"]
        assert not m[f"line_F_out_{cell}_all_the_way"]
    assert m["out_use_minus_late"] == pytest.approx(0.38, abs=0.01)
    assert m["whole_early"] == pytest.approx(0.1)


def test_without_the_gap_nothing_is_brought_back():
    out = dict.fromkeys(CELLS, 1.0) | {"use": 1.1, "all": 1.1}
    m = numbers(made_up(out))[1]
    assert m["out_use_minus_late_low"] > 0
    assert not any(m[k] for k in m if k.startswith(("line_A_out", "line_B_out", "line_F_out")))


def live(f: Field) -> None:
    for place in events(2, "L", 5, 1)[:20]:  # connections count as used only right after a poke
        f.poke(place)
        f.run(500)


def test_put_back_touches_only_what_it_should():
    w, g = wiring(2301)
    old = (w.src < w.n_grid) & (w.dst < w.n_grid)
    f = Field(w, 5, 60_000, ARMS["both"])
    f.mute(np.arange(w.n_grid, w.n))
    live(f)
    s = f.state()
    then = {"use": f.use(), "weight": s.w.copy(), "threshold": s.base.copy()}
    live(f)
    now = {"use": f.use(), "weight": f.state().w, "threshold": f.state().base}
    assert all(not np.array_equal(now[k], then[k]) for k in now)
    for what in BACK.values():
        twin = f.clone()
        put_back(twin, then, what, old)
        s = twin.state()
        after = {"use": twin.use(), "weight": s.w, "threshold": s.base}
        for k, v in after.items():
            mine = old if k != "threshold" else np.arange(w.n) < w.n_grid
            np.testing.assert_array_equal(v[mine], (then if k in what else now)[k][mine])
            np.testing.assert_array_equal(v[~mine], now[k][~mine])
