"""Counted after the fact for notes/exp2_20261229.md: which half of "does both" fails.

python research/rule-reversal/code/look2.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from judge2 import ENDS, HERE, Table, table


def look(long: Table) -> dict[str, dict[str, float]]:
    out = {}
    for arm, q in long.items():
        four = np.array([q[f"{k}_{e}"] for k in ("old", "new") for e in ENDS])
        first = np.array([q[f"first_{e}"] for e in ENDS])
        kept, right = four.min(0) >= 0.75, first.min(0) > 0.5
        out[arm] = {
            "wirings": len(kept),
            "kept_all_four": int(kept.sum()),
            "right_one_first": int(right.sum()),
            "does_both": int((kept & right).sum()),
            # before anything changes there is only one memory: what the reading can reach
            "first_with_one_memory": float(q["first_1_160"].mean()),
        }
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    got = {b: look(table(a.results / f"exp2_long_{b}")) for b in ("a", "b")}
    text = json.dumps(got, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
