"""Counted after the main run; no line was set for any of it.

python research/scene-or-rule/code/look1.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
from change import PLANS, quantities
from run import boot  # research/rule-reversal/code

HERE = Path(__file__).resolve().parents[1]


def why(q: dict[str, float], kind: str) -> str:
    """The first thing that isn't as it should be."""
    if q["right"]:
        return "right"
    if kind in ("rule", "same") and q["grew"] > 0 and q["others"] == 1 and not q["apart"]:
        return "right but for a seat more"
    if not q["ready"]:
        return "not every scene had a seat before the change"
    if q["others"] < 1:
        return "another scene lost its seat"
    if kind == "rule":
        if q["moved"]:
            return "changed, and a second seat has it too" if q["apart"] else "changed, old kept"
        return "taken as another scene" if q["apart"] else "nobody has it"
    if not q["keeps"]:
        return "scene 0 lost its seat"
    if q["apart"]:
        return "two seats have it"
    return "the two changed seats" if q["moved"] else "nobody has it"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    rows: list[dict[str, Any]] = []
    for b in ("a", "b"):
        with gzip.open(a.results / f"exp1_{b}" / "raw.jsonl.gz", "rt") as f:
            rows += [json.loads(x) for x in f]
    out: dict[str, Any] = {}
    for arm in PLANS["change"].arms:
        mine = [r for r in rows if r["arm"] == arm]
        kind, qs = arm.split("_")[1], [quantities(r) for r in mine]
        got: dict[str, Any] = {"why": dict(Counter(why(q, kind) for q in qs).most_common())}
        got["both_have_a_seat"] = float(np.mean([q["keeps"] and max(q["moved"], q["apart"])
                                                 for q in qs]))  # fmt: skip
        got["bent"] = dict(sorted(Counter(len(r["bent"]) for r in mine).items()))
        # the first change of a seat: strained how often, since how long, is it the right pair?
        wait = []
        for r in mine:
            for t, _, _, new in r["bent"][:1]:
                odd = 12 + r["odd"]
                seen = [x for x, _, x2 in r["strained"] if x <= t and x2 == new]
                wait.append([len(seen), (t - seen[0]) / 1000 if seen else np.nan,
                             float(new == r["pairs"][odd])])  # fmt: skip
        if wait:
            got["first_bend_times_strained_seconds_right_pair"] = np.nanmedian(wait, 0).tolist()
        for k in ("odd_early", "odd_mid", "odd_late", "kept_late", "first_it_late"):
            x = [q[k] for q in qs if k in q]
            if x:
                got[k] = boot(np.array(x))
        x = [q["odd_late"] for q in qs if "odd_late" in q]
        if x:
            got["odd_late_wirings_under_half"] = int(np.sum(np.array(x) < 0.5))
        got["seeds_not_right"] = [r["seed"] for r, q in zip(mine, qs, strict=True)
                                  if not q["right"]]  # fmt: skip
        out[arm] = got
    text = json.dumps(out, indent=1, ensure_ascii=False)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
