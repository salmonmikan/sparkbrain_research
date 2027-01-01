"""The counts of look6.py for the 48 wirings of experiment 7: no pass lines.

python research/scene-or-rule/code/look7.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

from look6 import look

HERE = Path(__file__).resolve().parents[1]
ARMS = ("clear", "spare", "twice")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    rows = []
    for b in ("a", "b", "c"):
        with gzip.open(a.results / f"exp7_{b}" / "raw.jsonl.gz", "rt") as f:
            rows += [json.loads(x) for x in f]
    got = {arm: look([r for r in rows if r["arm"] == arm]) for arm in ARMS}
    text = json.dumps(got, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
