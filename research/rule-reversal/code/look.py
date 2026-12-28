"""Looked at after the run (not a pass line): how many wirings hold both, one by one.

python research/rule-reversal/code/look.py [--out OUT]
"""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path
from typing import Any

from run import quantities

HERE = Path(__file__).resolve().parents[1]


def look(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for arm in dict.fromkeys(r["arm"] for r in rows):
        q = [quantities(r) for r in rows if r["arm"] == arm]
        out[arm] = {
            "wirings": len(q),
            "both_after_turn": sum(min(x["old_2_160"], x["new_2_160"]) >= 0.75 for x in q),
            "both_after_return": sum(min(x["old_3_160"], x["new_3_160"]) >= 0.75 for x in q),
            "both_at_both": sum(
                min(x[f"{k}_{at}"] for k in ("old", "new") for at in ("2_160", "3_160")) >= 0.75
                for x in q
            ),
            # which one comes out stronger, right at the end of each period
            "right_one_first": sum(
                x["newfirst_2_160"] > 0.5 and x["newfirst_3_160"] < 0.5 for x in q
            ),
            "rounds_old_1": dict(sorted(Counter(x["rounds_old_1"] for x in q).items())),
            "rounds_old_3": dict(sorted(Counter(x["rounds_old_3"] for x in q).items())),
        }
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    got = {}
    for b in ("a", "b"):
        with gzip.open(HERE / "results" / f"exp1_long_{b}" / "raw.jsonl.gz", "rt") as f:
            got[b] = look([json.loads(x) for x in f])
    text = json.dumps(got, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
