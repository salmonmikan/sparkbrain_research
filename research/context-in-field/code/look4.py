"""Counted after the results of experiment 4 were seen; not used for any line.

own_kept, own_sparks: see look2.py.

python research/context-in-field/code/look4.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import numpy as np
from look2 import own_kept, own_sparks
from run import boot  # research/rule-reversal/code
from uneven import ARMS, quantities

HERE = Path(__file__).resolve().parents[1]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    rows = []
    for b in ("a", "b"):
        with gzip.open(a.results / f"exp4_{b}" / "raw.jsonl.gz", "rt") as f:
            rows += [json.loads(x) for x in f]
    rows.sort(key=lambda r: r["seed"])
    got: dict = {}
    first, wrong = {}, {}
    for arm in ARMS:
        mine = [r for r in rows if r["arm"] == arm]
        q = [quantities(r) for r in mine]
        first[arm] = np.array([x["back_first"] for x in q])
        wrong[arm] = np.array([x["misheard"] for x in q])
        got[arm] = {"own_kept": boot(np.array([own_kept(r) for r in mine])),
                    **({"own_sparks": boot(np.array([own_sparks(r) for r in mine]))}
                       if "table" not in arm else {}),
                    "misheard_over_20%": int((wrong[arm] > 0.2).sum()),
                    "misheard_median": float(np.median(wrong[arm])),
                    "misheard_max": float(wrong[arm].max())}  # fmt: skip
    many = wrong["wide"] > 0.2
    got["back_first where wide misheard > 20% / the rest"] = {
        arm: [float(first[arm][many].mean()), float(first[arm][~many].mean())]
        for arm in ARMS}  # fmt: skip
    got["back_first ring_told-table_told"] = boot(first["ring_told"] - first["table_told"])
    text = json.dumps(got, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
