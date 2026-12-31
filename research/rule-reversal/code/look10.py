"""Counted after the fact for notes/exp10_20261231.md: is the scene heard and kept on return, and
are the slow wirings those in which it is not? In how many wirings is one form ahead? Do the
unchanged scenes fail now and then, or is it always the same rests that do?

python research/rule-reversal/code/look10.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
from exp10 import PLANS, quantities
from judge2 import HERE
from look3 import read
from look9 import FIRST, visits
from run import TRIES, boot


def fails(row: dict[str, Any]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Per reading, unchanged scene and cue: does another rest come as much or more (as ``first``
    in exp5.reading, a tie counts as failing)? How much more than after the other cues does the
    right one come? Per reading and scene: was the scene heard in at least 9 of 10 tries?"""
    pairs = [(tuple(c), tuple(r)) for c, r in row["pairs"]]
    n = len(row["tests"][0]["hits"])  # scenes; exp13.py has a row of rests more than that
    has = [[pairs[k + i][1] for k in range(0, len(pairs), 3)] for i in range(3)]
    fail, gains = (np.zeros((len(row["tests"]), n, 3)) for _ in range(2))
    for t, test in enumerate(row["tests"]):
        for s, h in enumerate(test["hits"]):
            early = np.array(h, float)[:, :, 0] / TRIES
            for i in range(3):
                gain = {
                    r: early[i, list(r)].mean()
                    - np.mean([early[j, list(r)].mean() for j in range(3) if r not in has[j]])
                    for r in set(has[i])
                }
                mine = gain.pop(has[i][s])
                fail[t, s, i], gains[t, s, i] = mine <= max(gain.values()) + 1e-9, mine
    heard = np.array([t["right"] for t in row["tests"]]) / TRIES >= 0.9
    return fail[:, 1:], gains[:, 1:], heard[:, 1:]


def stuck(rows: list[dict[str, Any]]) -> dict[str, Any]:
    fail, gains, heard = (np.array(x) for x in zip(*map(fails, rows), strict=True))
    times = fail.sum(1)  # of the 5 readings
    always = times >= 4
    return {
        "rests": int(times.size),
        "failed_n_times": np.bincount(times.astype(int).ravel(), minlength=6).tolist(),
        "share_of_failures_in_4_or_5_times": float(times[always].sum() / times.sum()),
        "gain_4_or_5_times": float(gains.mean(1)[always].mean()),
        "gain_others": float(gains.mean(1)[~always].mean()),
        "fails_scene_heard": float(fail[heard].mean()),
        "fails_scene_not_heard": float(fail[~heard].mean()),
    }


def spread(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    right = {}
    for arm in dict.fromkeys(r["arm"] for r in rows):
        mine = sorted((r for r in rows if r["arm"] == arm), key=lambda r: r["seed"])
        q = [quantities(r) for r in mine]
        right[arm] = np.array([x["right"] for x in q])
        heard, let_go = (np.array(x) for x in zip(*(visits(r) for r in mine), strict=True))
        well = (heard & ~let_go).sum(1) >= 6  # of the first 8 visits to scene 0 since
        out[arm] = {
            "wirings": len(mine),
            "misheard_at_first": float(1 - heard.mean()),
            "let_go": float(let_go.mean()),
            **{f"new_{n}_{name}": boot(np.array([x[f"new_{n}"] for x in q])[at])
               for n in (4, 8, 16) for name, at in (("heard_well", well), ("not", ~well))
               if at.any()},
            "heard_well_in": int(well.sum()),
            "unchanged_scenes": stuck(mine),
        }  # fmt: skip
    gap = right["voice"] - right["plain"]
    out["right_voice_ahead_in"] = int((gap > 1e-9).sum())
    out["right_plain_ahead_in"] = int((gap < -1e-9).sum())
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    rows = {x: [r for b in ("a", "b") for r in read(a.results / f"exp10_{x}_{b}")] for x in PLANS}
    text = json.dumps({"first_visits": FIRST, **{x: spread(r) for x, r in rows.items()}}, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
