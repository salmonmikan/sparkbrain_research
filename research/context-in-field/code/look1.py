"""Counted after the main run (not pass lines): where ``ring`` is weaker than ``table``.

python research/context-in-field/code/look1.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from judge1 import HERE, table
from run import boot  # research/rule-reversal/code


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    t = [table(a.results / f"exp1_{b}") for b in ("a", "b")]
    both = {arm: {k: np.concatenate([x[arm][k] for x in t]) for k in t[0][arm]} for arm in t[0]}
    me, it = both["ring"], both["table"]
    got = {f"{k}_ring-table": boot(me[k] - it[k])
           for k in ("first_end", "first_end_60000", "here_end", "least_end", "came_end",
                     "wrong_end", "does_all_end", "right_end", "stood", "alive_end")}  # fmt: skip
    got["same_wirings_weak"] = [float(np.corrcoef(me[k], it[k])[0, 1])
                                for k in ("first_end", "here_end", "came_end")]  # fmt: skip
    for k in ("first_2", "first_4", "first_8", "first_16", "first_32", "first_80"):
        got[f"{k}_ring"], got[f"{k}_table"] = boot(me[k]), boot(it[k])
    text = json.dumps(got, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
