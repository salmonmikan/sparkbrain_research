"""Counted after the results of experiment 5 were seen; not used for any line.

own_kept, own_sparks: see look2.py. ``apart``: the share of the fields whose four scenes have four
ears of their own at the end. ``changed``: how often, in the second half of the life, the ear that
answers a scene is not the one that answered it the time before.

python research/context-in-field/code/look5.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
from typing import Any

import numpy as np
from handed import ARMS, quantities
from look2 import own_kept, own_sparks
from run import boot  # research/rule-reversal/code

HERE = Path(__file__).resolve().parents[1]


def changed(row: dict[str, Any]) -> float:
    last, turns, end = {}, [], row["learned"][-1][0]
    of = {tuple(sorted(s)) for s in row["scenes"]}
    for t, ear, on in row["learned"]:
        if tuple(on) in of:
            if t > end / 2 and tuple(on) in last:
                turns.append(last[tuple(on)] != ear)
            last[tuple(on)] = ear
    return float(np.mean(turns)) if turns else 0.0


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    rows = []
    for b in ("a", "b"):
        with gzip.open(a.results / f"exp5_{b}" / "raw.jsonl.gz", "rt") as f:
            rows += [json.loads(x) for x in f]
    rows.sort(key=lambda r: r["seed"])
    got: dict[str, Any] = {}
    q = {arm: [quantities(r) for r in rows if r["arm"] == arm] for arm in ARMS}
    first = {arm: np.array([x["back_first"] for x in q[arm]]) for arm in ARMS}
    for arm in ARMS:
        mine = [r for r in rows if r["arm"] == arm]
        wrong = np.array([x["misheard"] for x in q[arm]])
        got[arm] = {"own_kept": boot(np.array([own_kept(r) for r in mine])),
                    **({"own_sparks": boot(np.array([own_sparks(r) for r in mine]))}
                       if "table" not in arm else {}),
                    "misheard_median": float(np.median(wrong)),
                    "misheard_max": float(wrong.max())}  # fmt: skip
    pool = [r for r in rows if r["arm"] == "pool"]
    apart = np.array([x["one_each"] == 1 for x in q["pool"]])
    got["pool"] |= {"apart": float(apart.mean()),
                    "settled_min": min(x["settled"] for x in q["pool"]),
                    "taken": boot(np.array([x["taken"] for x in q["pool"]])),
                    "alive_max": max(x["alive"] for x in q["pool"]),
                    "changed": boot(np.array([changed(r) for r in pool]))}  # fmt: skip
    got["back_first where every scene has one ear / the rest"] = {
        arm: [float(first[arm][apart].mean()), float(first[arm][~apart].mean())]
        for arm in ARMS}  # fmt: skip
    got["back_first ring_told-table_told"] = boot(first["ring_told"] - first["table_told"])
    text = json.dumps(got, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
