"""Write the bench result.json for the ignition-stability claims (C001-C008).

Runs ``dev_ignition_f3d.py`` (both the #212/#166/SwitchWorld path and the #210 path) into
``--out`` and computes every metric again from the per-cell / per-episode raw rows it writes
(``raw_rows.jsonl.gz`` and ``raw_210.jsonl.gz``), not from ``summary.json``.

    PYTHONPATH=src python research/ignition-stability/code/run.py --out <dir>

``--reuse`` skips the run and reads the raw rows already in ``--out`` (for checking a stored
result). About 90 s on one CPU.
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import os
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
PROBES = ("pure1", "pure3", "reeval1", "reeval3")
THEME = "ignition-stability"


def _rows(path: Path) -> list[dict[str, Any]]:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return [json.loads(line) for line in fh]


def probe_counts(rows: list[dict[str, Any]], path: str) -> dict[tuple[str, str], dict[str, int]]:
    """(candidate, probe) -> changed cells / changed episodes / ignition delta."""
    out: dict[tuple[str, str], dict[str, int]] = defaultdict(
        lambda: {"cells": 0, "episodes": 0, "ign_delta": 0, "total_cells": 0}
    )
    for r in rows:
        if r.get("path") != path:
            continue
        n = sum(a != b for a, b in zip(r["beliefs"], r["base_beliefs"], strict=True))
        s = out[(r["candidate"], r["probe"])]
        s["total_cells"] += 1
        s["cells"] += bool(n)
        s["episodes"] += n
        s["ign_delta"] += sum(r["ignitions"]) - sum(r["base_ignitions"])
    return out


def switch_diff(rows: list[dict[str, Any]], candidate: str, key: str) -> float:
    by = {(r["candidate"], r["seed"]): r[key] for r in rows if r.get("path") == "switchworld"}
    seeds = sorted({s for c, s in by if c == "current"})
    diffs = [
        by[(candidate, s)] - by[("current", s)]
        for s in seeds
        if by[(candidate, s)] is not None and by[("current", s)] is not None
    ]
    return mean(diffs)


def grid_p1(rows: list[dict[str, Any]], candidate: str) -> int:
    return sum(
        bool(r["metrics"]["post_padding_first_ignition"])
        for r in rows
        if r.get("path") == "grid166" and r["candidate"] == candidate
    )


def metrics_from_raw(out: Path) -> dict[str, float]:
    rows = _rows(out / "raw_rows.jsonl.gz")
    rows_210 = _rows(out / "raw_210.jsonl.gz")
    p212 = probe_counts(rows, "212")
    p210 = probe_counts(rows_210, "210")
    m: dict[str, float] = {
        "current_grid166_p1": grid_p1(rows, "current"),
        "f3b_grid166_p1": grid_p1(rows, "F3b"),
        "f3f_grid166_p1": grid_p1(rows, "F3f"),
        "current_probe212_pure1_cells_changed": p212[("current", "pure1")]["cells"],
        "f3b_probe212_cells_changed_max": max(p212[("F3b", p)]["cells"] for p in PROBES),
        "f3f_probe212_episodes_changed_all_probes": sum(
            p212[("F3f", p)]["episodes"] for p in PROBES
        ),
        "f3f_probe212_abs_ignition_delta_all_probes": sum(
            abs(p212[("F3f", p)]["ign_delta"]) for p in PROBES
        ),
        "f3b_probe210_cells_changed_max": max(p210[("F3b", p)]["cells"] for p in PROBES),
        "f3f_probe210_episodes_changed_all_probes": sum(
            p210[("F3f", p)]["episodes"] for p in PROBES
        ),
        "f3f_probe210_abs_ignition_delta_all_probes": sum(
            abs(p210[("F3f", p)]["ign_delta"]) for p in PROBES
        ),
        "f3b_switchworld4000_accuracy_diff": switch_diff(rows, "F3b", "accuracy_all_steps"),
        "f3f_switchworld4000_accuracy_diff": switch_diff(rows, "F3f", "accuracy_all_steps"),
        "f3f_switchworld4000_recovery_diff": switch_diff(rows, "F3f", "recovery_rate"),
        "f3f_switchworld4000_latency_diff": switch_diff(rows, "F3f", "mean_switch_latency"),
    }
    return {k: round(float(v), 6) for k, v in m.items()}


def _commit(out: Path) -> str:
    """The commit the raw rows were produced at (from the run's manifest)."""
    manifest = json.loads((out / "raw_rows_manifest.json").read_text(encoding="utf-8"))
    return str(manifest["git_commit_at_run"])[:8]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--reuse", action="store_true")
    args = ap.parse_args()
    out = args.out if args.out.is_absolute() else ROOT / args.out
    if not args.reuse:
        env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
        script = HERE / "dev_ignition_f3d.py"
        for extra in ([], ["--path-210"]):
            subprocess.run(
                [sys.executable, "-B", str(script), "--output", str(out), *extra],
                cwd=ROOT,
                env=env,
                check=True,
                stdout=subprocess.DEVNULL,
            )
    metrics = metrics_from_raw(out)
    rel = out.relative_to(ROOT).as_posix() if out.is_relative_to(ROOT) else str(out)
    result = {
        "schema": "sparkbrain-result/1",
        "theme": THEME,
        "agent": "claude-duet",
        "command": "python research/ignition-stability/code/run.py --out {out}",
        "commit": _commit(out),
        "seeds": list(range(4000, 4080)),
        "config": {
            "candidates": ["current", "F3b", "F3d", "F3e", "F3f"],
            "probes": list(PROBES),
            "replay_212": "#212 saved rows (#217 version), 240 cells",
            "replay_210": "#210 legacy-engine rows, 288 cells",
            "grid166": "frozen #166 protocol",
            "switchworld": {"seeds": [4000, 4079], "steps": 30},
            "metrics_from": "raw rows, not summary.json",
        },
        "metrics": metrics,
        "raw": [f"{rel}/raw_rows.jsonl.gz", f"{rel}/raw_210.jsonl.gz"],
        "created": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
    }
    (out / "result.json").write_text(
        json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    print(json.dumps(metrics, indent=1))


if __name__ == "__main__":
    main()
