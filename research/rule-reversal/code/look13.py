"""Counted after the fact for notes/exp13_20261231.md: in how many wirings quieting helps with a
rest that nothing had before, what comes first when the new rest does not, and whether that goes
with a scene that was not heard.

python research/rule-reversal/code/look13.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
from exp13 import NEW, OLD, quantities
from judge2 import HERE
from look3 import read
from look11 import by_arm
from run import TRIES, boot

COMPARED = (*(f"new_{n}" for n in NEW), *(f"back_{n}" for n in OLD), "others_end", "stuck")


def winners(row: dict[str, Any], t: int) -> list[str]:
    """Per cue of scene 0 at reading t: which rest comes most by the time one is due, counted as
    in exp5.reading: the new one, the old one, another scene's, or several alike (tie)?"""
    pairs = [(tuple(c), tuple(r)) for c, r in row["pairs"]]
    n = len(row["scenes"])
    has = [[pairs[3 * s + i][1] for s in range(n + 1)] for i in range(3)]
    early = np.array(row["tests"][t]["hits"][0], float)[:, :, 0] / TRIES
    got = []
    for i in range(3):
        gain = {
            r: early[i, list(r)].mean()
            - np.mean([early[j, list(r)].mean() for j in range(3) if r not in has[j]])
            for r in dict.fromkeys(has[i])
        }
        top = [r for r, g in gain.items() if g > max(gain.values()) - 1e-9]
        name = {has[i][0]: "old", has[i][n]: "new"}
        got.append("tie" if len(top) > 1 else name.get(top[0], "other"))
    return got


def spread(rows: list[dict[str, Any]]) -> dict[str, Any]:
    arms = by_arm(rows)
    q = {a: [quantities(r) for r in mine] for a, mine in arms.items()}
    v = {a: {k: np.array([x[k] for x in each]) for k in each[0]} for a, each in q.items()}
    out: dict[str, Any] = {}
    for a, mine in arms.items():
        out[a] = {}
        for k, visits in enumerate(NEW):
            won = np.array([winners(r, 1 + k) for r in mine])
            heard = np.array([r["tests"][1 + k]["right"][0] for r in mine]) / TRIES >= 0.9
            new = (won == "new").mean(1)
            out[a][f"new_{visits}"] = {
                "came_first": {
                    w: round(float((won == w).mean()), 3) for w in ("new", "old", "other", "tie")
                },
                "scene_heard_in": int(heard.sum()),
                "new_first_scene_heard": boot(new[heard]) if heard.any() else None,
                "new_first_scene_not_heard": boot(new[~heard]) if (~heard).any() else None,
            }
        if a != "plain":
            gap = {k: v[a][k] - v["plain"][k] for k in COMPARED}
            out[a]["ahead_behind_plain"] = {
                k: [int((g > 1e-9).sum()), int((g < -1e-9).sum())] for k, g in gap.items()
            }
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    got = spread([r for b in ("a", "b") for r in read(a.results / f"exp13_fresh_{b}")])
    text = json.dumps(got, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
