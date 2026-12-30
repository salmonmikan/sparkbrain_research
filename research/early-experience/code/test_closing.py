"""Checks for experiment 2 of early-experience: made-up marks with a known answer."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from closing import (  # noqa: E402
    ARM_NAMES,
    LEVELLED,
    MIDDLE,
    TIMES,
    closing,
    field,
    numbers,
    waited,
)
from early import LEFT, LOOKS, PARTS, RIGHT, grams, load, net, save, totals  # noqa: E402

SEEDS, REPEATS = [1, 2], 3


def made_up(halves: dict[str, float], noise: float = 0.3) -> dict[str, Any]:
    """Marks that halve every ``halves[kind]`` seconds of the wait."""
    rng = np.random.default_rng(3)
    raw: dict[str, Any] = {"wirings": [1, 2, 3, 4], "seeds": SEEDS, "repeats": REPEATS,
                           "arms": list(ARM_NAMES), "gram": {}, "spread": {}, "start": {},
                           "lives": {}}  # fmt: skip
    size = {"young": 1.0, LEVELLED: 0.5}
    size |= {f"{k}{t}": 0.5 ** (t / halves[k]) for k in TIMES for t in TIMES[k]}
    for t in raw["wirings"]:
        for arm in ARM_NAMES:
            for look in LOOKS:
                fields = [{(arm, look): {"d": [
                    size[arm] ** 0.5 * rng.standard_normal(2000)
                    + noise * rng.standard_normal((REPEATS, 2000)) for _ in PARTS]}}
                    for _ in SEEDS]  # fmt: skip
                raw["gram"][t, arm, look] = grams(fields, arm, look)
                raw["spread"][t, arm, look] = np.ones(len(PARTS))
            raw["start"][t, arm] = np.ones(3)
    return raw


def test_closing_reads_the_first_half() -> None:
    left = np.array([[0.9, 0.7, 0.3, 0.6], [0.4, 0.3, 0.2, 0.1], [0.9, 0.9, 0.8, 0.7]])
    assert closing((5, 10, 20, 40), left) == pytest.approx([15, 5 * 0.5 / 0.6, 40])


def test_the_end_comes_back_and_the_lines_follow() -> None:
    m = numbers(made_up({"even": 15.0, "mid": 60.0, "mix": 15.0, "quiet": 60.0}))[1]
    assert m["links_later_closing_even"] == pytest.approx(15, abs=2)
    assert m["links_later_closing_mid"] == pytest.approx(60, abs=6)
    assert m["roles_later_closing_even"] == pytest.approx(15, abs=2)
    got = {k: v for k, v in m.items() if k.startswith("line_A")}
    assert len(got) == 7
    assert all(v == (0 if "5b" in k else 1) for k, v in got.items()), got


def test_without_a_difference_the_lines_do_not_pass() -> None:
    m = numbers(made_up(dict.fromkeys(TIMES, 1e6)))[1]
    got = {k: v for k, v in m.items() if k.startswith("line_A") and k[6] in "123"}
    assert not any(got.values()), got
    assert m["line_A5b_it_holds_at_first"] == 1
    assert m["links_later_closing_even"] == 160


def test_the_raw_file_gives_the_same_numbers(tmp_path: Path) -> None:
    raw = made_up({"even": 15.0, "mid": 60.0, "mix": 15.0, "quiet": 60.0})
    save(tmp_path / "raw.npz", raw)
    a, b = numbers(raw)[1], numbers(load(tmp_path / "raw.npz"))[1]
    assert a.keys() == b.keys()
    assert all(a[k] == pytest.approx(b[k]) for k in a)


def test_the_waits_are_what_their_names_say() -> None:
    w = net(41)
    assert not set(MIDDLE) & set(LEFT + RIGHT)
    s = waited(w, 1, ARM_NAMES)
    assert tuple(s) == ARM_NAMES
    assert s["quiet160"][1].max() == 0 and s["even5"][1].max() > 0
    assert s["even160"][1].sum() > s["even5"][1].sum()
    assert totals(w, s[LEVELLED][0].w) == pytest.approx(totals(w, s["young"][0].w))
    again = waited(w, 1, ("mid20",))["mid20"][0]
    assert np.array_equal(again.w, s["mid20"][0].w)


def test_one_field_keeps_every_life() -> None:
    got = field((41, 1, 1, ("young", "mid5")))[2]
    assert got["mid5", "later"]["lives"].shape[:2] == (1, 2)
    assert np.abs(got["mid5", "later"]["d"][0]).max() > 0
