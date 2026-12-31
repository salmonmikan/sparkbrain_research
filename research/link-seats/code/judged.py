#!/usr/bin/env python3
"""Keep the verdict of a run as true / false / null (undecided), line by line, for claims.toml.

python research/link-seats/code/judged.py DIR...    # DIR/summary.json -> DIR/judged.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

SAID = {"met": True, "missed": False, "undecided": None}


def lines(verdict: dict[str, object]) -> dict[str, bool | None]:
    """The lines alone; how the plan words the answer stays in summary.json."""
    return {k: SAID[v] for k, v in verdict.items() if isinstance(v, str) and v in SAID}


if __name__ == "__main__":
    for name in sys.argv[1:]:
        out = Path(name)
        verdict = json.loads((out / "summary.json").read_text())["verdict"]
        (out / "judged.json").write_text(json.dumps(lines(verdict), indent=1) + "\n")
