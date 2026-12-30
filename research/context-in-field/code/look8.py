"""Counted after the results were seen (no pass line rests on it): experiment 8.

python research/context-in-field/code/look8.py [--results DIR]
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import numpy as np
from judge8 import HERE
from run import boot  # research/rule-reversal/code
from savings import ARMS, READ, quantities


def once_seated(q: dict[str, float]) -> float:
    """The first reading taken when the scene's ring had once been right in a whole visit."""
    return next((q[f"at{n}"] for n in READ if n >= q["within"] and f"at{n}" in q), q["end0"])


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    a = p.parse_args()
    got: dict[str, list[dict[str, float]]] = {arm: [] for arm in ARMS}
    for b in ("a", "b"):
        with gzip.open(a.results / f"exp8_{b}" / "raw.jsonl.gz", "rt") as f:
            for row in sorted(map(json.loads, f), key=lambda r: r["seed"]):
                q = quantities(row)
                q["seated"] = once_seated(q)
                q["new_born"] = float(
                    sum(x[1][0] == "X" and x[2] is None for x in row["births"])
                    - (len(row["left"]) if not row["arm"].endswith("_new") else 0)
                )
                got[row["arm"]].append(q)
    for arm, qs in got.items():
        shown = ("at0", "at1", "at2", "at4", "at8", "at16", "seated", "end0", "within", "new_born")
        print(f"{arm:9s}", " ".join(f"{k} {np.nanmean([q.get(k, np.nan) for q in qs]):.2f}"
                                   for k in shown))  # fmt: skip
    for arm in ("back", "kept"):
        for k in ("early", "seated", "within"):
            x = np.array([p[k] - q[k] for p, q in zip(got[arm], got[f"{arm}_new"], strict=True)])
            print(
                f"{arm} - new: {k:7s}",
                " ".join(f"{v:+.3f}" for v in boot(x)),
                f"higher {int((x > 0).sum())} lower {int((x < 0).sum())} of {len(x)}",
            )


if __name__ == "__main__":
    main()
