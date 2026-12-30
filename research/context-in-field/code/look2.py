"""Counted after the results of experiment 2 were seen; not used for any line.

own_kept: ``kept`` of the rule that was away, only in its own scene (``back_kept`` is the mean over
all four scenes touched; a unit that needs its ring is silent in the other three by design).
own_sparks: share of the scene-and-cue pairs (12) with a living unit that was born in that scene.
``sparks_kept`` counts a rest once per cue, so a unit of one scene can stand in for another's; the
ring arms need their own. Which ring a unit listens to was not written down: this is by the
scene that was there at its birth, so it can only be too high (when that scene was misheard).

python research/context-in-field/code/look2.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import numpy as np
from exp2 import ARMS, quantities
from exp5 import reading  # research/rule-reversal/code
from run import boot

HERE = Path(__file__).resolve().parents[1]
TRIES = 12


def own_kept(row: dict) -> float:
    pairs = [(tuple(c), tuple(r)) for c, r in row["pairs"]]
    return float(np.mean([reading(np.array(row["tests"][1 + s]["hits"][s], float) / TRIES,
                                  pairs, s)[2][s] for s in (0, 1)]))  # fmt: skip


def own_sparks(row: dict) -> float:
    return len({b[1] for b in row["births"] if b[2] is None and b[1][0] in "XYZW"}) / 12


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    rows = []
    for b in ("a", "b"):
        with gzip.open(a.results / f"exp2_{b}" / "raw.jsonl.gz", "rt") as f:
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
                       if "ring" in arm else {}),
                    "misheard_over_20%": int((wrong[arm] > 0.2).sum()),
                    "misheard_median": float(np.median(wrong[arm]))}  # fmt: skip
    many = wrong["ring"] > 0.2
    got["ring back_first where misheard > 20% / the rest"] = [
        float(first["ring"][many].mean()), float(first["ring"][~many].mean())]  # fmt: skip
    got["corr back_first"] = {f"{x}-{y}": float(np.corrcoef(first[x], first[y])[0, 1])
                              for x, y in (("ring", "table"), ("ring", "ring_told"))}  # fmt: skip
    text = json.dumps(got, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
