"""Hand-run checks: python -m pytest research/ignition-stability/code/test_ws_task.py"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import ws_compare as c  # noqa: E402
import ws_task as t  # noqa: E402

SEEDS = range(0, 60)


@pytest.mark.parametrize(("kind", "layout"), c.CELLS)
def test_asked_object_is_out_of_view_and_answers_are_balanced(kind: str, layout: str) -> None:
    qs = [c.question(kind, layout, s, "main") for s in SEEDS]
    for q in qs:
        assert q.observations[-1].obj not in q.asked
        assert set(q.asked) <= {o.obj for o in q.observations}
        times = [o.time for o in q.observations]
        assert times == sorted(times) and times[-1] < q.query_time
    if kind != "what":
        assert sum(q.answer for q in qs) == len(qs) / 2


def test_final_identity_is_uniform() -> None:
    answers = [c.question("what", "visits", s, "main").answer for s in range(3000)]
    assert all(abs(answers.count(x) / 3000 - 1 / 3) < 0.03 for x in t.LABELS)


def test_reader_uses_only_the_newest_item_of_the_asked_object() -> None:
    q = c.question("what", "visits", 0, "main")
    x = q.asked[0]
    other = next(o for o in t.OBJECTS if o != x)
    items = [t.Item(other, "toy", 9.0), t.Item(x, "dog", 8.0), t.Item(x, "cat", 7.0)]
    assert t.read_workspace(q, items) == "dog"
    assert t.read_workspace(q, items[:1]) is None
    assert t.score(q, None) == pytest.approx(1 / 3)


@pytest.mark.parametrize("clock", c.CLOCKS)
@pytest.mark.parametrize(("kind", "layout"), c.CELLS)
def test_without_ignition_the_score_is_exactly_chance(clock: str, kind: str, layout: str) -> None:
    for seed in range(5):
        q = c.question(kind, layout, seed, "main")
        items = c.workspace_items(c.run_question(q, clock, {"ignition_threshold": 99.0}))
        assert items == []
        assert t.score(q, t.read_workspace(q, items)) == t.CHANCE[kind]


def test_probes_keep_the_question_and_only_add_inputs() -> None:
    q = c.question("live", "mixed", 3, "main")
    u = c.question("live", "mixed", 3, "unrelated")
    assert (u.asked, u.answer, u.query_time) == (q.asked, q.answer, q.query_time)
    assert tuple(o for o in u.observations if o.obj) == q.observations
    r = c.question("live", "mixed", 3, "resend")
    ids = [o.evidence_id for o in r.observations]
    assert r.answer is True and len(ids) > len(set(ids))


def test_rows_are_reproducible() -> None:
    job = ("main", "same", "visits", [1, 2, 3], tuple(c.CLOCKS))
    assert c.run_job(job) == c.run_job(job)
