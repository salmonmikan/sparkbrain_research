"""Hand-run checks: python -m pytest research/ignition-stability/code/test_idle_task.py"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import idle_compare as c  # noqa: E402
import idle_task as t  # noqa: E402
import ws_compare as w  # noqa: E402


@pytest.mark.parametrize("job", t.JOBS)
def test_conditions_share_the_observations_and_only_add_inputs(job: str) -> None:
    for seed in range(20):
        plain = c.episode(job, "plain", seed)
        ids = [o.evidence_id for o in plain.observations]
        assert len(ids) == len(set(ids))
        for condition in ("ambient", "resend"):
            more = c.episode(job, condition, seed)
            assert more.visits == plain.visits
            assert set(plain.observations) < set(more.observations)
            fresh = {o.evidence_id for o in more.observations if o.obj} - set(ids)
            assert not fresh


def test_commit_identities_are_constant() -> None:
    for seed in range(20):
        visits = c.episode("commit", "plain", seed).visits
        assert len({(v.obj, v.label) for v in visits}) == len(t.OBJECTS)


def test_tallies() -> None:
    visits = (t.Visit("a", "cat", 5.0), t.Visit("b", "dog", 9.0), t.Visit("c", "toy", 12.0))
    ep = t.Episode(visits, ())
    acts = [
        t.Act("a", "dog", 1.0),
        t.Act("a", "cat", 2.0),
        t.Act("a", "cat", 3.0),
        t.Act("b", "dog", 8.0),
    ]
    assert t.tally_commit(ep, acts) == {"units": 3, "right": 1, "wrong": 1}
    assert t.tally_upkeep(ep, acts) == {"units": 3, "right": 2, "every": 4, "changed": 3}


@pytest.mark.parametrize("clock", c.CLOCKS)
def test_probe_does_not_change_the_engine(clock: str) -> None:
    for seed in range(5):
        ep = c.episode("upkeep", "resend", seed)
        acts, causes = c.run_episode(ep, clock)
        plain = w.run_question(ep, clock)  # needs only .observations
        assert len(causes) == len(acts)
        assert [(i.hypothesis_id, i.time) for i in plain.ignitions] == [
            (f"hypothesis:{a.obj}:{a.label}", a.time) for a in acts
        ]


def test_break_even_price() -> None:
    old = {"right": 6, "wrong": 0, "units": 6, "every": 12, "changed": 6}
    new = {"right": 5, "wrong": 0, "units": 6, "every": 6, "changed": 6}
    r = c.compare([(new, old)] * 10, "upkeep/every")
    assert r["break_even_price"] == pytest.approx(1 / 6, abs=1e-5)
    assert r["by_price"]["0.5"]["net"] > 0 > r["by_price"]["0.1"]["net"]
    assert c.compare([(new, old)] * 10, "upkeep/changed")["break_even_price"] is None
