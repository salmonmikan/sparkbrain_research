"""Counted after the fact for notes/exp7_20261230.md: where does it matter whether a clearly heard
scene is doubted? How many wirings take a real change in? Does doubting pay over experiments 5 to 7?

python research/rule-reversal/code/look7.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
from exp7 import quantities
from judge2 import HERE
from judge7 import AFTER
from look3 import read
from look6 import by_hearing, given_up
from run import boot

SHARES = (("under_3%", 0.0, 0.03), ("3_to_10%", 0.03, 0.10), ("10%_and_more", 0.10, 1.01))


def by_mishearing(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The wirings by how often another scene stood at a cue in ``plain``: back_first per arm."""
    q = {(r["arm"], r["seed"]): quantities(r) for r in rows}
    arms = list(dict.fromkeys(a for a, _ in q))
    share = {s: v["wrong_at"] for (a, s), v in q.items() if a == "plain"}
    out: dict[str, Any] = {}
    for name, lo, hi in SHARES:
        mine = [s for s, x in share.items() if lo <= x < hi]
        out[name] = {"wirings": len(mine)}
        if mine:
            out[name] |= {a: boot(np.array([q[a, s]["back_first"] for s in mine])) for a in arms}
    return out


def taken_in(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Share of the wirings in which the new rests come first more often than the old ones."""
    out: dict[str, Any] = {}
    for arm in dict.fromkeys(r["arm"] for r in rows):
        q = [quantities(r) for r in rows if r["arm"] == arm]
        out[arm] = {v: float(np.mean([x[f"first_{at}"] < 0.5 for x in q])) for v, at in AFTER}
    return out


def across_experiments(results: Path) -> dict[str, Any]:
    """doubt - plain in back_first, over every wiring so far with four alike scenes (exp 5 to 7)."""
    gains = []
    for e in (5, 6, 7):
        rows = [r for b in ("a", "b") for r in read(results / f"exp{e}_alike_{b}")]
        q = {(r["arm"], r["seed"]): quantities(r)["back_first"] for r in rows}
        gains.append([q["doubt", s] - q["plain", s] for a, s in q if a == "plain"])
    out = {f"exp{e}": boot(np.array(g)) for e, g in zip((5, 6, 7), gains, strict=True)}
    return {"wirings": sum(map(len, gains)), **out, "all": boot(np.concatenate(gains))}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    alike, changed = ([r for b in ("a", "b") for r in read(a.results / f"exp7_{part}_{b}")]
                      for part in ("alike", "changed"))  # fmt: skip
    got = {"by_mishearing": by_mishearing(alike), "taken_in": taken_in(changed),
           "by_hearing": by_hearing(alike), "given_up": given_up(alike),
           "across_experiments": across_experiments(a.results)}  # fmt: skip
    text = json.dumps(got, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
