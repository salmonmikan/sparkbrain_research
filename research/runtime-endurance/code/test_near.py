"""near.py: the slope is within a life and hour, and both counts and shares are read right."""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import near
import numpy as np
import pytest


def life(rng: np.random.Generator, slope: float) -> dict:
    hours = []
    for hour in range(24):
        row: dict = {"hour": hour}
        if hour + 1 in near.TIMES:
            n = rng.integers(0, 5, 4)
            base = float(rng.normal(0, 5))  # of this hour: must not matter
            row["learn"] = {"each": {
                "alike": [{"hear": [[0, 0, 0], [int(k % 2), int(k), 0]],
                           "step": [[0, 0], [0, 0], [int(k), 9], [0, 9]]} for k in n],
                "ways": [[[0.5, base + slope * k] for k in n], [[0.5, 0.1]] * 4]}}  # fmt: skip
        hours.append(row)
    return {"hours": hours}


def test_the_slope_is_found_and_the_hour_does_not_matter() -> None:
    rng = np.random.default_rng(3)
    got = near.slopes({w: near.orders(life(rng, 0.2)) for w in range(6)})
    its = got["a step the other way"]
    assert np.allclose(its["other way"], 0.2, atol=1e-3)
    assert np.allclose(its["less"], 0.2, atol=1e-3)
    assert np.allclose(its["taught way"], 0.0, atol=1e-3)
    assert got["two or three places of an end"]["other way"] == its["other way"]
    assert got["a step as taught"] == {"mean": 0.0}  # nobody has one: no slope


def test_an_hour_without_the_count_is_left_out() -> None:
    assert near.orders({"hours": [{"learn": {"orders": []}} for _ in range(24)]}) == []


def test_line_w_goes_to_the_judged_lines(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    rng = np.random.default_rng(4)
    (tmp_path / "lives").mkdir()
    for w in range(4):
        x = life(rng, 0.2) | {"arm": "a-less", "wiring": w}
        (tmp_path / "lives" / f"{w}.json.gz").write_bytes(
            gzip.compress(json.dumps(x, default=float).encode()))  # fmt: skip
    (tmp_path / "judged.json").write_text('{"a_less": {"learn_pairs": {"h1": "supported"}}}')
    (tmp_path / "result.json").write_text('{"metrics": {"x": 1}}')
    monkeypatch.setattr("sys.argv", ["near.py", str(tmp_path)])
    near.main()
    judged = json.loads((tmp_path / "judged.json").read_text())["a_less"]
    assert judged["alike_slope"] == {"all": near.YES["yes"]} and "learn_pairs" in judged
    metrics = json.loads((tmp_path / "result.json").read_text())["metrics"]
    assert metrics["x"] == 1 and metrics["near1_less__a-less__lo"] > 0
