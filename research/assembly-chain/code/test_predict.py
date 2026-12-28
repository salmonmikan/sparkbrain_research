"""predict.py where the answer is known."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import predict
import predict_why


def _rows(link, wirings=40):
    rng = np.random.default_rng(1)
    rows = []
    for t in range(wirings):
        for way in ("LR", "RL"):
            c, b = rng.random(2)
            gain = link * (c + b) / 2 + (1 - link) * rng.random()
            rows.append({"topology": t, "way": way, "carry": c, "back": b, "gain": gain})
    return predict.scored(rows)


def test_ranks_share_ties():
    assert predict.ranks([5, 1, 5, 9]).tolist() == [1.5, 0, 1.5, 3]
    assert predict.spearman([1, 2, 3], [10, 20, 90]) == pytest.approx(1)
    assert predict.spearman([1, 1, 1], [1, 2, 3]) == 0


def test_back_counts_far_to_middle_only():
    weights = np.zeros((6, 6))
    owner = np.array([0, 0, 1, 1, 2, 2])  # near, middle, far
    weights[4, 2], weights[5, 3], weights[0, 2], weights[2, 4] = 1.0, -0.5, 7.0, 7.0
    assert predict.back(weights, owner, 1, 2) == pytest.approx(0.25)


def test_weights_are_shares_of_the_threshold():
    w = predict.share_weights(80)
    assert w.shape == (128, 128)
    exc = np.unique(np.round(w[w > 0], 3))
    assert exc[-1] == pytest.approx(0.34 * 3 / 0.52, abs=1e-3)  # a neighbour onto a receptor
    assert ((w >= 0).all(1) | (w <= 0).all(1)).all()  # a source keeps one sign


def test_told_when_linked_not_when_random():
    linked, random = predict.judge(_rows(1.0)), predict.judge(_rows(0.0))
    assert predict.verdict(linked) == {"predict": "yes", "carry": "yes", "back": "yes"}
    assert predict.verdict(random)["predict"] != "yes"
    assert linked["gain_high"] > linked["gain_low"]
    assert abs(random["rho_score"][0]) < 0.3 and random["chance_score"] < 0.3


def test_no_verdict_with_too_few_wirings():
    s = predict.judge(_rows(1.0, 39))
    assert predict.verdict(s) == {"predict": "not enough wirings"}


def test_halves_agree_only_when_the_gain_belongs_to_the_wiring():
    rng = np.random.default_rng(2)
    own, noise = rng.random((80, 1)), rng.random((80, 12))
    assert predict_why.halves(own + 0.1 * noise)[0] > 0.9
    assert abs(predict_why.halves(noise)[0]) < 0.2
