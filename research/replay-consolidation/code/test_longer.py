"""The lines of experiment 6, and what the two fields were taught."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import longer
from keep import TAUGHT, relay


def test_only_one_of_the_fields_had_an_order_before(monkeypatch):
    began, then = [], []

    class Live:
        def __getattr__(self, name):
            return lambda *a: None

    def lived(seed, before, topology, physics, kind, more_ms):
        began.append((before, kind))
        return Live()

    cycles = relay.cycles
    monkeypatch.setattr(longer.give, "lived", lived)
    monkeypatch.setattr(longer.give, "install", lambda: None)
    monkeypatch.setattr(longer.keep, "learned", lambda *a: ())
    monkeypatch.setattr(
        longer.keep, "read", lambda *a: (longer.np.ones((1, 4), int), longer.np.zeros(5))
    )
    monkeypatch.setattr(relay, "cycles", lambda arm, *a: then.append(arm) or cycles(arm, *a))
    for arm in TAUGHT:
        rows, about = longer.life((1, arm, 9701, None, None, [0, 1, 2], (0, 5, 9)))
        assert about.shape == (2, 3, 5) and len(rows) == 6
    assert began == [("LMR", "f10"), ("none", "f10"), ("RML", "f10"), ("none", "f10")]
    assert then == ["RML", "RML", "LMR", "LMR"]
    assert not len(longer.life((1, "shuffled", 9701, None, None, [0, 1, 2], (0, 5, 9)))[0])


def test_times_start_at_zero():
    with pytest.raises(ValueError):
        longer.collect([1], 9701, 1, (5, 6, 7))


def test_the_lines(monkeypatch):
    def verdict(second, sharing):
        got = dict(first_later=[0.0, -0.01, 0.01], second_later=second, sharing=sharing)
        monkeypatch.setattr(longer.keep, "means", lambda rows, pairs, level: dict(got))
        return longer.over_wirings([])["verdict"]

    flat, down, wide = [0.0, -0.04, 0.04], [-0.2, -0.3, -0.1], [-0.02, -0.08, 0.04]
    slightly = [-0.02, -0.03, -0.01]
    assert [verdict(x, flat)["second"] for x in (flat, slightly, down, wide)] == [
        "stays", "stays", "sinks", "open"
    ]  # fmt: skip
    said = [verdict(flat, x) for x in (flat, slightly, down, wide)]
    assert [v["sharing"] for v in said] == [False, True, True, False]
    assert [v["no_sharing"] for v in said] == [True, True, False, False]
