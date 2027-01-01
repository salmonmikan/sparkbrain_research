"""Small try 6: does calling the chain up again and again carry it further?

    python research/memory-to-memory/code/practice.py --out DIR --from EXP3_TOPOLOGY_DIR

The wirings, places, seeds and teaching of experiment 3, then 40 more turns (20 s) with learning
still on:

  recall  only the starts are poked (A or C, 20 times each): what follows comes from the field
  rest    nothing is poked

Experiment 3 itself (nothing after the teaching) is the row "none". Used wirings, exploration, no
lines.

    python research/memory-to-memory/code/practice.py --out DIR --across EXP3_DIR    # the table
"""

from __future__ import annotations

import argparse
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import chain  # first: it puts the shared code on the path

# isort: split
import base
import numpy as np
import order
import three
from chain_across import told

ARMS = {"recall": "turns+recall", "rest": "turns+rest"}
WHAT = ("own", "other", "M", "B")
EXP3 = dict(zip(WHAT, ("own", "other", "first", "second"), strict=True))


def table(out: Path, exp3: Path) -> None:
    rows = [json.loads(f.read_text()) for f in sorted(out.glob("t*/summary.json"))]
    olds = [json.loads((exp3 / f"topology{r['topology']}/summary.json").read_text()) for r in rows]

    def share(arm: str, read: str, what: str) -> np.ndarray:
        if arm == "none":
            return 100 * np.array([s[f"{EXP3[what]}_turns_{read}"][0] for s in olds])
        return 100 * np.array([s[f"{arm}_{read}"][what] for s in rows])

    def lead(arm: str, read: str) -> np.ndarray:
        return share(arm, read, "own") - share(arm, read, "other")

    print("| after | poke | own | other | M | B | lead ± 2 s.e., wirings above 0 |")
    for arm in ("none", *ARMS):
        for read in chain.READS:
            four = " | ".join(f"{share(arm, read, k).mean():.1f}" for k in WHAT)
            print(f"| {arm} | {read} | {four} | {told(lead(arm, read))} |")
    for a, b in (("recall", "none"), ("recall", "rest"), ("rest", "none")):
        for read in ("start", "second", "third"):
            print(f"{a} - {b}, {read}:", told(lead(a, read) - lead(b, read)))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--from", type=Path, dest="source")
    p.add_argument("--across", type=Path)
    p.add_argument("--jobs", type=int, default=4)
    a = p.parse_args()
    if a.across:
        return table(a.out, a.across)
    old = json.loads((a.source / "summary.json").read_text())
    if not old["usable"]:
        raise SystemExit(f"{a.source}: not usable")
    with np.load(a.source / "raw.npz") as z:
        owner = z["owner"]
    at, who, seeds = old["at"], old["place_assembly"], list(range(*three.SEEDS))
    todo = [
        (s, k, x, old["topology"], owner, at, who)
        for k in ARMS.values()
        for x in chain.PAIRS
        for s in seeds
    ]
    with Pool(a.jobs) as pool:
        got = np.array(pool.map(chain.life, todo, chunksize=1))
    got = got.reshape(len(ARMS), len(chain.PAIRS), len(seeds), 2, len(chain.READS), len(WHAT))
    a.out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(a.out / "raw.npz", share=got, seeds=seeds, arms=list(ARMS))
    summary: dict[str, Any] = {"topology": old["topology"], "at": at}
    for arm, x in zip(ARMS, got.mean((1, 2, 3)), strict=True):
        for read, y in zip(chain.READS, x, strict=True):
            summary[f"{arm}_{read}"] = dict(zip(WHAT, y.round(4).tolist(), strict=True))
    shown = order.exp1.shown
    extra = {
        "theme": "memory-to-memory",
        "command": "python research/memory-to-memory/code/practice.py"
        f" --out {shown(a.out)} --from {shown(a.source)}",
        "raw": [f"{shown(a.out)}/raw.npz"],
        "seeds": seeds,
        "config": {"window_ms": chain.WINDOW, "gap_ms": base.GAP, "turns_after": chain.AFTER},
    }
    order.record(a.out, summary, extra)
    print(old["topology"], {k: v for k, v in summary.items() if k.endswith("start")})


if __name__ == "__main__":
    main()
