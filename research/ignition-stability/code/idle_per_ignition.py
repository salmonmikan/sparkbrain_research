"""Accuracy lost per ignition saved in workspace_report (C017-C019), from the stored rows.

python research/ignition-stability/code/idle_per_ignition.py
"""

from __future__ import annotations

import gzip
import json
from collections import defaultdict
from pathlib import Path

ROWS = Path(__file__).resolve().parents[1] / "results" / "ws_compare" / "raw_rows.jsonl.gz"


def main() -> None:
    total: dict[tuple[str, str], list[float]] = defaultdict(lambda: [0, 0.0, 0.0])
    with gzip.open(ROWS, "rt", encoding="utf-8") as fh:
        for r in map(json.loads, fh):
            if r["condition"] == "main":
                t = total[(r["kind"], r["clock"])]
                t[0] += 1
                t[1] += r["score"]
                t[2] += r["ignitions"]
    for kind in ("what", "same", "live"):
        n, s0, i0 = total[(kind, "current")]
        m, s1, i1 = total[(kind, "F3f")]
        assert n == m
        lost, saved = (s0 - s1) / n, (i0 - i1) / n
        print(f"{kind}: n={n} lost={lost:.4f} saved={saved:.2f} per_ignition={lost / saved:.4f}")


if __name__ == "__main__":
    main()
