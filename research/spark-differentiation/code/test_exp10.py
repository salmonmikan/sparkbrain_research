"""Checks for experiment 10 of spark-differentiation."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from exp5 import born, members, wiring  # noqa: E402
from exp10 import MARKED, WITH_YOUNG, Raw, firm, numbers  # noqa: E402
from field import Field  # noqa: E402
from lab import LEFT, RIGHT  # noqa: E402
from run import ARMS  # noqa: E402


def lived(minutes: float, by: float, ruled: bool = True) -> tuple[Field, np.ndarray]:
    """Three seconds of settling, a birth and 20 seconds of pokes; which connections are new."""
    w = wiring(2201)
    g = members(w)
    f = Field(w, 1, 23_000, ARMS["both"])
    f.mute([*g["elder"], *g["young"]])
    f.run(3000)
    born(f, g["elder"], g["young"])
    if ruled:
        firm(f, np.zeros(f.m), g["elder"], minutes, by)
    for k in range(40):
        f.poke(LEFT if k % 2 else RIGHT)
        f.run(500)
    return f, np.isin(w.src, g["elder"])


def test_nothing_changes_when_firm_is_one_or_the_time_is_over():
    plain = lived(0, 0, ruled=False)[0].state().w
    assert np.array_equal(plain, lived(2.0, 1.0)[0].state().w)
    assert np.array_equal(plain, lived(0.0, 100.0)[0].state().w)


def test_new_connections_keep_more_only_while_they_are_young():
    out = {}
    for name, minutes in (("never", 0.0), ("short", 5 / 60), ("long", 2.0)):
        f, new = lived(minutes, 100.0)
        out[name] = f.state().w[new].sum() / f.net.w[new].sum()
    assert out["never"] < out["short"] < out["long"]


def test_a_copy_of_the_field_keeps_the_rule():
    w = wiring(2201)
    f = Field(w, 1, 8000, ARMS["both"])
    firm(f, np.zeros(f.m), members(w)["elder"], 2.0, 100.0)
    c = f.clone()
    assert np.array_equal(f.run(8000), c.run(8000))
    assert np.array_equal(f.state().w, c.state().w)


def made_up(young_second: float, keep: float) -> Raw:
    """Without elder a fifth of the first side is lost, without young ``young_second`` of the
    second (nothing without the rule). Of the old Sparks' mark ``keep`` is there with the rule,
    twice that where nobody is born."""
    t, s, n = 5, 4, 30
    rng = np.random.default_rng(2)
    wobble = 1 + 0.01 * rng.standard_normal((t, s, 1, 1))
    raw: Raw = {}
    first = np.array([1, 1, -1, -1.0])  # LL, LR, RL, RR
    for f in (*WITH_YOUNG, "nobody"):
        raw[f"meta_{f}"] = np.ones((t, s, 4 if f in MARKED else 2, 2))
        for k in ("elder", "young") if f != "nobody" else ("elder",):
            raw[f"wire_{k}_{f}"] = np.ones((t, s, 4 if f in MARKED else 2, 3))
            a, b = (0.2, 0.0) if k == "elder" else (0.0, young_second if f != "both" else 0.0)
            x, y = 200 * (1 - a), 50 * (1 - b)
            one = np.array([[200, 50, x, y], [50, 200, y, x]])  # lives LR and RL
            if f in MARKED:
                one = np.stack([one[0], one[0], one[1], one[1]])
            for c in ("", "all_"):
                raw[f"cut_{c}{k}_{f}"] = wobble * one
    unit = rng.standard_normal((t, 1, 1, 1, n, 6))
    x = unit * np.array([1, -1.0])[None, None, :, None, None, None]
    raw["roles_start"] = np.broadcast_to(x, (t, s, 2, 2, n, 6))
    for f, part in (("rule", keep), ("nobody", 2 * keep)):
        x = part * unit * first[None, None, :, None, None, None]
        raw[f"roles_{f}"] = np.broadcast_to(x, (t, s, 4, 2, n, 6))
    return raw


def test_what_was_put_in_is_read_back():
    m = numbers(made_up(0.1, 0.4))[1]
    assert m["lost_first_elder_rule"] == pytest.approx(0.2)
    assert m["lost_second_young_rule"] == pytest.approx(0.1)
    assert m["lost_second_young_rule_minus_both"] == pytest.approx(0.1)
    assert m["mark_rule"] == pytest.approx(0.4)
    assert m["mark_nobody"] == pytest.approx(0.8)
    assert m["mark_change"] == pytest.approx(-0.5)
    assert m["bias_rule"] == pytest.approx(150 / 125)  # over the mean of the two sides
    met = {k for k, v in m.items() if v and k.startswith("line_")}
    assert {k.split("_")[1] for k in met if "_rule_" in k and "all" not in k} >= {"S1", "S3", "S4"}
    assert m["line_S4_both_young_more_than_elder_on_the_second"] == 0
    assert m["line_K1_mark_of_the_first_falls"] == 1
    assert m["line_K1n_mark_falls_by_less_than_a_quarter"] == 0
