"""Counted after the fact for notes/exp6_20261229.md: is a scene that was away recalled wrongly
because it was not heard, or although it was?

python research/rule-reversal/code/look6.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
from exp6 import quantities
from judge2 import HERE
from look3 import read
from look5 import standing
from run import TRIES, boot


def by_hearing(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The readings after 80 visits without the scene (two per wiring), by how many of the 12
    tries heard it: how often does its own rest come first?"""
    out: dict[str, Any] = {}
    for arm in dict.fromkeys(r["arm"] for r in rows):
        got = []
        for r in rows:
            if r["arm"] == arm:
                q = quantities(r)
                got += [(r["tests"][1 + s]["right"][s] / TRIES, q[f"back{s}_first"])
                        for s in (0, 1)]  # fmt: skip
        heard, first = np.array(got).T
        out[arm] = {}
        for name, k in (("all", heard > 0.99), ("most", (heard >= 0.5) & (heard <= 0.99)),
                        ("few", heard < 0.5)):  # fmt: skip
            out[arm][name] = {"readings": int(k.sum())}
            if k.any():
                out[arm][name]["first"] = boot(first[k])
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    rows = [r for b in ("a", "b") for r in read(a.results / f"exp6_alike_{b}")]
    got = {"by_hearing": by_hearing(rows), "after_a_wrong_start": standing(rows)}
    text = json.dumps(got, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
