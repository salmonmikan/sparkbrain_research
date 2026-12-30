"""Counted after the results of experiment 6 were seen; not used for any line.

Scene 3 shares one of its three cue-and-rest pairs with scene 0, whose ear and ring it takes over
in ``yields``. ``first``: how often the right rest comes first after scene 3, for the two cues that
had another rest in scene 0 (differs) and for the one that had the same (same). ``old``: how many of
the three units born in scene 0 are alive at the end (label X). ``within``: the visits to scene 3
until its ring, and no other, first goes at every cue; ``never``: fields where that did not happen.

python research/context-in-field/code/look6.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
from typing import Any

import numpy as np
from exp1 import TRIES
from run import boot  # research/rule-reversal/code
from seats import ARMS, quantities

HERE = Path(__file__).resolve().parents[1]


def by_cue(row: dict[str, Any], here: int) -> list[float]:
    """``first`` of exp5.reading, cue by cue, after scene ``here`` at the end of the life."""
    hits = np.array(row["tests"][-1]["hits"][here], float)[:, :, 0] / TRIES
    has = [[tuple(row["pairs"][3 * s + i][1]) for s in range(4)] for i in range(3)]
    got = []
    for i, mine in enumerate(has):
        gain = {}
        for rest in mine:
            not_its = [j for j in range(3) if rest not in has[j]]
            gain[rest] = hits[i, list(rest)].mean() - np.mean([hits[j, list(rest)].mean()
                                                               for j in not_its])  # fmt: skip
        best = [r for r, g in gain.items() if g > max(gain.values()) - 1e-9]
        got.append((mine[here] in best) / len(best))
    return got


def within(row: dict[str, Any]) -> float:
    ok = np.array(row["stood"]).reshape(len(row["where"]), -1).min(1)
    mine = ok[np.array(row["where"]) == 3]
    return float(np.argmax(mine) + 1) if mine.any() else float("nan")


def look(row: dict[str, Any]) -> dict[str, float]:
    cues = by_cue(row, 3)
    same = [i for i in range(3) if row["pairs"][i][1] == row["pairs"][9 + i][1]]
    alive = {b[1] for b in row["births"] if b[2] is None}
    got = {"same": float(np.mean([cues[i] for i in same])),
           "differs": float(np.mean([cues[i] for i in range(3) if i not in same])),
           "old": float(sum(f"X{i}" in alive for i in range(3))),
           "new": float(sum(f"W{i}" in alive for i in range(3)))}  # fmt: skip
    assert abs(np.mean(cues) - quantities(row)["new_first"]) < 1e-9
    return got


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    rows = []
    for b in ("a", "b"):
        with gzip.open(a.results / f"exp6_{b}" / "raw.jsonl.gz", "rt") as f:
            rows += [json.loads(x) for x in f]
    rows.sort(key=lambda r: r["seed"])
    got: dict[str, Any] = {}
    per: dict[str, dict[str, np.ndarray]] = {}
    for arm in ARMS:
        mine = [r for r in rows if r["arm"] == arm]
        looked = [look(r) for r in mine]
        per[arm] = {k: np.array([x[k] for x in looked]) for k in looked[0]}
        got[arm] = {k: boot(x) for k, x in per[arm].items()}
        q = [quantities(r) for r in mine]
        got[arm]["alive_max"] = max(x["alive"] for x in q)
        got[arm]["max_hz"] = max(x["max_hz"] for x in q)
        if arm != "unasked":
            n = np.array([within(r) for r in mine])
            got[arm]["within_median"] = float(np.nanmedian(n)) if (n == n).any() else None
            got[arm]["within_max"] = float(np.nanmax(n)) if (n == n).any() else None
            got[arm]["never"] = int((n != n).sum())
    for one, other in (("yields", "spare"), ("yields", "doors"), ("yields", "stays")):
        for k in ("same", "differs"):
            got[f"{k} {one}-{other}"] = boot(per[one][k] - per[other][k])
    main_arm = [r for r in rows if r["arm"] == "yields"]
    kept = [quantities(r) for r in main_arm]
    got["yields"]["lowest_kept_heard"] = min(x["kept_heard"] for x in kept)
    got["yields"]["lowest_new_heard"] = min(x["new_heard"] for x in kept)
    got["yields"]["fields_not_giving_way"] = [r["seed"] for r, x in zip(main_arm, kept, strict=True)
                                               if not x["gave_way"]]  # fmt: skip
    got["unasked"]["fields_forgetting"] = [r["seed"] for r in rows if r["arm"] == "unasked"
                                           and not quantities(r)["still_known"]]  # fmt: skip
    text = json.dumps(got, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
