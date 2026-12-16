"""Checks the stored result against its raw rows without rerunning the 30-minute experiment.

Not under ``tests/``, so CI does not collect it. Run by hand:
``python -m pytest research/v05-assembly-revision/code/test_run.py``
"""

from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))

import run  # noqa: E402
from claims import result_problems  # noqa: E402

MAIN = ROOT / "research/v05-assembly-revision/results/main"


def _raw() -> list[dict]:
    with gzip.open(MAIN / "raw_rows.jsonl.gz", "rt", encoding="utf-8") as fh:
        return [json.loads(line) for line in fh]


def test_result_metrics_follow_from_raw_rows() -> None:
    summary = json.loads((MAIN / "summary.json").read_text(encoding="utf-8"))
    splits = {
        arm: {int(k): v for k, v in rows.items()}
        for arm, rows in summary["splits_by_series"].items()
    }
    agg = run.aggregate(run.series_metrics(_raw()), splits)
    fac = run.factorial(agg)
    ref = json.loads((MAIN / "reference_check.json").read_text(encoding="utf-8"))
    recorded = json.loads((MAIN / "result.json").read_text(encoding="utf-8"))
    assert result_problems(recorded) == []
    assert run.metrics_for_result(agg, fac, ref) == recorded["metrics"]


def test_every_arm_and_series_has_all_rows() -> None:
    counts: dict[tuple[str, int], int] = {}
    for row in _raw():
        key = (row["arm"], row["series"])
        counts[key] = counts.get(key, 0) + 1
    # A1 32 + AA 64 + B 32 + A_return 32 + ABAB 32 + ABAC 32 = 224 rows.
    assert set(counts) == {(arm, i) for arm in run.ARMS for i in run.SERIES}
    assert set(counts.values()) == {224}
