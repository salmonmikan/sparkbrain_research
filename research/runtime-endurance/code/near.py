"""Experiment 11, why: are new orders learned worse where more living Sparks are like them?

    python research/runtime-endurance/code/near.py OUT [OUT ...]

Of every new order taught to a copy of the used field (``each`` in chain.py): what it has less than
in the newborn field, against counts of living Sparks made before it was taught. Compared only with
the other orders of the same life and hour, so neither the age of the field nor its wiring is in the
slope. The interval is over wirings (each left out in turn), 98.75%. Run after judge7.py: writes
near.json into OUT, and adds line W and the slopes to its judged.json and result.json.
"""

from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
from judge6 import TIMES, YES, t_at, word

WHAT = ("less", "other way", "taught way")  # of the value; of the two shares it is made of
W = ("two or three places of an end", "less")  # line W: this slope is above 0
COUNTS = {
    "one place of an end": lambda x: x["hear"][0][0] + x["hear"][1][0],
    "two or three places of an end": lambda x: sum(x["hear"][0][1:] + x["hear"][1][1:]),
    "a step the other way": lambda x: x["step"][2][0] + x["step"][3][0],
    "a step as taught": lambda x: x["step"][0][0] + x["step"][1][0],
}


def orders(x: dict[str, Any]) -> list[tuple[np.ndarray, np.ndarray]]:
    """Of each hour read: [order, count] and [order, what]"""
    out = []
    for at in TIMES:
        each = x["hours"][at - 1].get("learn", {}).get("each")
        if not each:
            continue
        here, newborn = (np.array(w) for w in each["ways"])
        more = here - newborn
        y = np.stack([more[:, 1] - more[:, 0], more[:, 1], more[:, 0]], axis=1)
        out.append((np.array([[f(a) for f in COUNTS.values()] for a in each["alike"]], float), y))
    return out


def slopes(per: dict[int, list[tuple[np.ndarray, np.ndarray]]]) -> dict[str, Any]:
    """count -> what -> [slope, low, high], one count at a time"""
    parts = []
    for its in per.values():
        xx, xy = 0.0, 0.0
        for x, y in its:
            x, y = x - x.mean(0), y - y.mean(0)
            xx, xy = xx + (x * x).sum(0), xy + x.T @ y
        parts.append((xx, xy))
    xx, xy = (np.array(p) for p in zip(*parts, strict=True))
    n = len(parts)
    wide = t_at(n - 1)
    out: dict[str, Any] = {}
    for i, name in enumerate(COUNTS):
        out[name] = {"mean": round(float(np.mean([x[:, i].mean() for its in per.values()
                                                  for x, _ in its])), 3)}  # fmt: skip
        left = xx[:, i].sum() - xx[:, i]
        if (left <= 0).any():
            continue  # as good as no order has one
        for j, what in enumerate(WHAT):
            all_, one = xy[:, i, j].sum() / xx[:, i].sum(), (xy[:, i, j].sum() - xy[:, i, j]) / left
            se = float(np.sqrt((n - 1) / n * ((one - one.mean()) ** 2).sum()))
            out[name][what] = [
                round(float(v), 4) for v in (all_, all_ - wide * se, all_ + wide * se)
            ]
    return out


def main() -> None:
    for out in map(Path, sys.argv[1:]):
        arms: dict[str, dict[int, list[Any]]] = {}
        for p in sorted((out / "lives").glob("*.json.gz")):
            x = json.loads(gzip.decompress(p.read_bytes()))
            arms.setdefault(x["arm"], {}).setdefault(x["wiring"], []).extend(orders(x))
        got = {arm: {"wirings": len(per), **slopes(per)} for arm, per in arms.items()}
        judged, result = (json.loads((out / f"{x}.json").read_text()) for x in ("judged", "result"))
        for arm, its in got.items():
            its["W"] = word(its[W[0]][W[1]], 0.0, above=True)
            judged[arm.replace("-", "_")]["alike_slope"] = {"all": YES[its["W"]]}
            for i, name in enumerate(COUNTS):
                result["metrics"][f"near{i}_mean__{arm}"] = its[name]["mean"]
                for what in WHAT:
                    key = f"near{i}_{what.replace(' ', '_')}__{arm}"
                    mid, low, high = its[name].get(what, [None] * 3)
                    if mid is not None:
                        result["metrics"] |= {key: mid, f"{key}__lo": low, f"{key}__hi": high}
        for name, what in (("judged", judged), ("result", result)):
            text = json.dumps(what, ensure_ascii=False, indent=1)
            (out / f"{name}.json").write_text(text + "\n")
        (out / "near.json").write_text(json.dumps(got, indent=1, ensure_ascii=False) + "\n")
        print(json.dumps(got, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
