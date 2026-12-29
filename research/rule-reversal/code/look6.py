"""Counted after the fact for notes/exp6_20261229.md: is a scene that was away recalled wrongly
because it was not heard, or although it was? Is a scene that was right given up for a wrong one?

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

MANY = 10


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


def given_up(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Visits that began in the right scene and had a wrong one at the sixth cue. Where that is so
    in MANY visits or more, the memory of one scene sits under the sign of another: what comes
    fits the wrong one better, and is written there again. ``run``: of the visits to one scene, how
    many in a row at most ended so. The last block: the same wirings in every arm, grouped by
    what happened in ``weigh``."""
    out: dict[str, Any] = {}
    many: dict[str, set[int]] = {}
    for arm in dict.fromkeys(r["arm"] for r in rows):
        lost, wrong, started, runs = {}, {}, {}, {}
        for r in (r for r in rows if r["arm"] == arm):
            stood = np.array(r["stood"]).reshape(len(r["where"]), -1) > 0
            gone = stood[:, 0] & ~stood[:, -1]
            lost[r["seed"]], wrong[r["seed"]] = int(gone.sum()), int((~stood[:, -1]).sum())
            started[r["seed"]] = int((~stood[:, 0]).sum())
            best = 0
            for s in range(len(r["scenes"])):
                now = 0
                for x in gone[np.array(r["where"]) == s]:
                    now = (now + 1) * int(x)
                    best = max(best, now)
            runs[r["seed"]] = best
        many[arm] = {s for s, x in lost.items() if x >= MANY}
        out[arm] = {
            "visits": len(rows[0]["where"]) * len(lost),
            "began_wrong": sum(started.values()),
            "ended_wrong": sum(wrong.values()),
            "began_right_ended_wrong": sum(lost.values()),
            "wirings_with_many": {str(s): lost[s] for s in sorted(many[arm])},
            "longest_run": {str(s): runs[s] for s in sorted(many[arm])},
        }
    q = {(r["arm"], r["seed"]): quantities(r) for r in rows}
    for name, k in (("many", True), ("few", False)):
        out[f"back_first_where_weigh_gave_up_{name}"] = {
            arm: boot(np.array([v["back_first"] for (a, s), v in q.items()
                                if a == arm and (s in many["weigh"]) == k]))
            for arm in many
        }  # fmt: skip
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    rows = [r for b in ("a", "b") for r in read(a.results / f"exp6_alike_{b}")
            if r["arm"] != "listens"]  # fmt: skip
    rows += [r for b in ("a", "b") for r in read(a.results / f"exp6_listens_{b}")]
    got = {"by_hearing": by_hearing(rows), "given_up": given_up(rows),
           "after_a_wrong_start": standing(rows)}  # fmt: skip
    text = json.dumps(got, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
