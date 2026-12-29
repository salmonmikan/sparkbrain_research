"""Checks for experiment 8 of spark-differentiation."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import exp7  # noqa: E402
from exp5 import wiring as plain_wiring  # noqa: E402
from exp7 import CASES, SIGN, Raw, groups  # noqa: E402
from exp8 import FIELDS, RIVAL, numbers, quiet, swap, wiring  # noqa: E402
from field import Field  # noqa: E402
from run import ARMS  # noqa: E402


def test_only_the_links_of_a_field_quiet_and_without_them_it_is_experiment_7():
    w, links = wiring(311)
    old = plain_wiring(311)
    g = exp7.members(w)
    m = len(old.w)
    assert sorted(np.concatenate(list(links.values()))) == list(range(m, m + 32))
    pairs = {k: {(int(w.src[e]), int(w.dst[e])) for e in v} for k, v in links.items()}
    twins = set(zip(g["elder"].tolist(), g["young"].tolist(), strict=True))
    assert pairs["rival"] == twins | {(b, a) for a, b in twins}
    assert not pairs["other"] & pairs["rival"]
    ends = [sorted(np.ravel(list(v)).tolist()) for v in pairs.values()]
    assert ends[0] == ends[1]  # every twin quiets one and is quieted by one in both

    def trunk(net, start) -> Field:  # noqa: ANN001
        f = Field(net, 3, 60_000, ARMS["both"])
        start(f)
        f.mute(g["young"])
        for _ in range(20):
            f.poke(range(5))
            f.run(500)
        return f

    new, seven = trunk(w, lambda f: quiet(f, links, "none")), trunk(old, lambda f: None)
    count = {}
    for field in FIELDS:
        f = new.clone()
        swap(f, field, g, links)
        for k, e in links.items():
            assert (f.state().w[e] == (RIVAL if k == field else 0)).all()
        f.poke(range(5))
        count[field] = f.run(5000)
    exp7.swap(seven, "kept", g)
    seven.poke(range(5))
    assert np.array_equal(seven.run(5000), count["kept"])
    assert not np.array_equal(count["rival"], count["kept"])
    assert count["none"][g["young"]].sum() == 0
    assert all(count[k][g["young"]].sum() > 0 for k in FIELDS[1:])


def made_up(share: dict[tuple[str, str], tuple[float, float]], twin: dict[str, float]) -> Raw:
    """Lives in which a group of a field holds this much of the first and second experience, and
    in which the two of a pair have this much of their own (0 = the same)."""
    rng, t, s = np.random.default_rng(1), 4, 6
    first, second = SIGN["first"], SIGN["second"]
    raw = {"meta_start": np.ones((t, s, 2, 2))}

    def cut(d: np.ndarray, size: float) -> np.ndarray:
        one = np.array([[100 + 5 * v, 100 - 5 * v, 100 - size - 5 * v, 100 - size + 5 * v]
                        for v in d])  # fmt: skip
        return np.broadcast_to(one, (t, s, *one.shape))

    pair = rng.standard_normal((t, 1, 1, 1, 8, 6))
    for k in ("old", "elder", "young"):
        own, mark = rng.standard_normal((2, t, 1, 1, 1, 8, 6))

        def lives(d: np.ndarray, own: np.ndarray, mark: np.ndarray = mark) -> np.ndarray:
            x = own + 0.05 * d[None, None, :, None, None, None] * mark
            full = (t, s, len(d), 2, 8, 6)
            return np.broadcast_to(x, full) + 0.02 * rng.standard_normal(full)

        raw[f"roles_{k}_start"] = lives(np.array([1.0, -1.0]), own)
        for case in CASES:
            for field in FIELDS:
                if k not in groups(field):
                    continue
                tag, (a, b) = f"{k}_{field}_{case}", share.get((k, field), (0.5, 0.5))
                x = own if k == "old" else pair + twin.get(field, 0.0) * own
                raw[f"roles_{tag}"] = lives(a * first + b * second, x)
                d = a * first + b * second
                if k == "old":
                    for y in ("", "all_"):
                        raw[f"cut_{y}twins_{field}_{case}"] = cut(d, 30)
                    raw[f"meta_{field}_{case}"] = np.ones((t, s, 4, 2))
                    if field != "none":
                        raw[f"alike_{field}_{case}"] = np.full((t, s, 4), 0.9)
                    continue
                raw[f"wire_{tag}"] = np.ones((t, s, 4, 4))
                for y in ("", "all_"):
                    raw[f"cut_{y}{tag}"] = cut(d, 10)
                    raw[f"cut_{y}{k}_alone_{field}_{case}"] = cut(d, 20)
    return raw


def test_numbers_read_back_what_was_put_in():
    share = {("elder", "rival"): (0.8, 0.0), ("young", "rival"): (0.1, 0.6)}
    m = numbers(made_up(share, {"rival": 3.0}))[1]
    # a loss is 10 of 100, and tilts by 10 per unit of experience to each side of it
    assert m["lost_young_rival_after_10"] == pytest.approx(0.1)
    assert m["leans_first_elder_rival_after_10"] == pytest.approx(0.2 * 0.8)
    assert m["leans_second_young_rival_after_10"] == pytest.approx(0.2 * 0.6)
    assert m["split_rival_after_10"] == pytest.approx(0.2 * (0.8 + 0.5))
    assert m["split_rival_minus_other_after_10"] == pytest.approx(0.2 * (0.8 + 0.5))
    assert m["apart_kept_after_10"] == pytest.approx(0, abs=0.02)
    assert m["apart_rival_after_10"] > 0.7
    assert m["alike_rival_after_10"] == pytest.approx(0.9)
    for k in ("T1", "T2", "T3", "T4", "T5", "T6", "T7", "T7o"):
        assert any(m[x] == 1 for x in m if x.startswith(f"line_{k}_"))
