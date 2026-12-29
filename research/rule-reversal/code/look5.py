"""Counted after the fact for notes/exp5_20261229.md: how well a scene that was away comes back,
by how often it was heard wrongly meanwhile; how soon the right scene stands again; the same
wirings with two and with four scenes.

python research/rule-reversal/code/look5.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
from exp3 import AWAY
from exp5 import PLANS, quantities
from judge5 import HERE
from look3 import read
from look4 import SHARES
from run import boot


def by_mishearing(rows: list[dict[str, Any]], part: str, what: str) -> dict[str, Any]:
    """Per wiring and scene: visits, of the 80 while it was away, in which the scene that was there
    did not stand at every cue (which one stood instead is not in the raw rows). The groups are
    those of ``plain``, so that every arm has the same wirings in a group."""
    got = {(r["arm"], r["seed"]): (r, quantities(r)) for r in rows}
    seeds, start = sorted({s for _, s in got}), PLANS[part].learn
    wrong = []
    for s in seeds:
        row = got["plain", s][0]
        least = np.array(row["stood"]).reshape(len(row["where"]), -1).min(1)
        wrong += [int((least[start + AWAY * k :][:AWAY] < 1).sum()) for k in (0, 1)]
    out: dict[str, Any] = {}
    for name, low, high in SHARES:
        k = np.array([low <= w <= high for w in wrong])
        out[name] = {"times": int(k.sum())}
        for arm in dict.fromkeys(a for a, _ in got):
            if k.any():
                v = [got[arm, s][1][f"back{j}_{what}"] for s in seeds for j in (0, 1)]
                out[name][arm] = round(float(np.mean(np.array(v)[k])), 3)
    return out


def by_share(rows: list[dict[str, Any]], what: str) -> dict[str, Any]:
    """Per wiring: the share of all cues at which ``plain`` had the wrong scene standing."""
    got = {(r["arm"], r["seed"]): quantities(r) for r in rows}
    seeds = sorted({s for _, s in got})
    wrong = np.array([got["plain", s]["misheard"] for s in seeds])
    out: dict[str, Any] = {}
    for low, high in ((0, 0.03), (0.03, 0.1), (0.1, 1.01)):
        k = (low <= wrong) & (wrong < high)
        out[f"{low}-{min(high, 1)}"] = {"wirings": int(k.sum())} | {
            arm: boot(np.array([got[arm, s][what] for s in seeds])[k])
            for arm in dict.fromkeys(a for a, _ in got) if k.any()
        }  # fmt: skip
    return out


def standing(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Of the visits in which the wrong scene stood at the first cue: how often the right one
    stood at each of the six cues."""
    out: dict[str, Any] = {}
    for arm in dict.fromkeys(r["arm"] for r in rows):
        stood = [np.array(r["stood"]).reshape(len(r["where"]), -1) for r in rows if r["arm"] == arm]
        wrong = [s[s[:, 0] < 1] for s in stood]
        if sum(map(len, wrong)):
            each = np.array([w.mean(0) for w in wrong if len(w)])
            out[arm] = {"visits": sum(map(len, wrong)), "wirings": len(each),
                        "right_at_cue": each.mean(0).round(3).tolist()}  # fmt: skip
    return out


def life(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out = {}
    for arm in dict.fromkeys(r["arm"] for r in rows):
        qs = [quantities(r) for r in rows if r["arm"] == arm]
        out[arm] = {
            "sparks_alive": float(np.mean([q["alive"] for q in qs])),
            "hz": float(np.mean([q["hz"] for q in qs])),
            "hz_most_in_a_second": max(q["max_hz"] for q in qs),
            "doubted_median": float(np.median([q["doubted"] for q in qs])),
            "misheard_median": float(np.median([q["misheard"] for q in qs])),
        }
    return out


def same_wirings(few: list[dict[str, Any]], many: list[dict[str, Any]]) -> dict[str, Any]:
    """Two scenes against four (part four), on the wirings that had both. couple: even = 0.5."""
    out: dict[str, Any] = {}
    for arm in dict.fromkeys(r["arm"] for r in few):
        a = {r["seed"]: quantities(r) for r in few if r["arm"] == arm}
        b = {r["seed"]: quantities(r) for r in many if r["arm"] == arm and r["seed"] in a}
        out[arm] = {k: {"two": boot(np.array([a[s][k] for s in sorted(b)])),
                        "four": boot(np.array([b[s][k] for s in sorted(b)]))}
                    for k in ("back_couple", "back_turned", "misheard")}  # fmt: skip
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    rows = {part: [r for b in ("a", "b") for r in read(a.results / f"exp5_{part}_{b}")]
            for part in PLANS}  # fmt: skip
    got = {
        "alike_back_first_by_mishearing": by_mishearing(rows["alike"], "alike", "first"),
        "alike_back_first_by_share_misheard": by_share(rows["alike"], "back_first"),
        "four_back_turned_by_share_misheard": by_share(rows["four"], "back_turned"),
        "after_a_wrong_start": {part: standing(r) for part, r in rows.items()},
        "life": {part: life(r) for part, r in rows.items()},
        "two_against_four": same_wirings(rows["two"], rows["four"]),
    }
    text = json.dumps(got, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
