"""Checks the result record without rerunning the 19-minute experiment.

Not under ``tests/``, so CI does not collect it. Run by hand:
``python -m pytest research/reverberation/code/test_run.py``
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))

import run  # noqa: E402
from claims import result_problems  # noqa: E402

MAIN = ROOT / "research/reverberation/results/main"


def test_metrics_match_summary() -> None:
    summary = json.loads((MAIN / "summary.json").read_text(encoding="utf-8"))
    metrics = run.metrics_from_summary(summary)
    recorded = json.loads((MAIN / "result.json").read_text(encoding="utf-8"))["metrics"]
    assert metrics == recorded


def test_write_result_is_valid(tmp_path: Path) -> None:
    for name in ("summary.json", "manifest.json", "raw_rows.jsonl.gz"):
        shutil.copy(MAIN / name, tmp_path / name)
    record = run.write_result(tmp_path, run.COMMAND)
    assert result_problems(record) == []
    assert record["metrics"]["edge_runaway_runs"] == 0.0
