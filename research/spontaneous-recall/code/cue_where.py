"""Which half of a silent order is missing? Looked at after the main run of experiment 3.

    python research/spontaneous-recall/code/cue_where.py --out DIR --root .../exp3/main

Reads the raw.npz of cue.py; no field runs again. Taught orders only, over all wirings together:

  halves   of the orders where both cues can be read: does the middle follow the start in at least
           half of the trials (first), and the own end the middle poked alone (second)
  then     of the trials where the middle followed the poked start: the own, the other end follows
  strict   the shares of the main run again, "silent" now being an order that never came up at all
"""

from __future__ import annotations

import argparse
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import cue
import numpy as np
from recall import amount, order
from two_recall import UP

SHARES = ("to_middle", "to_own", "mid_own", "mid_other")


def wiring(path: Path) -> dict[str, Any]:
    with np.load(path / "raw.npz") as z:
        got = cue.answers(dict(z))
    out: dict[str, Any] = {"topology": int(path.name.removeprefix("topology"))}
    own = got["own"][:, 0]
    for name, which in (("silent", own < UP), ("up", own >= UP)):
        x = {k: got[k][:, 0][which] for k in (*SHARES, "to_other", "start_on")}
        read = ~np.isnan(x["to_middle"]) & ~np.isnan(x["mid_own"])
        first, second = (x[k][read] >= cue.ANSWERS for k in ("to_middle", "mid_own"))
        for k, v in {
            "both": first & second, "only_first": first & ~second,
            "only_second": ~first & second, "neither": ~first & ~second,
        }.items():  # fmt: skip
            out[f"{k}_{name}"] = int(v.sum())
        # the shares are of the trials in which the start came on: back to numbers of trials
        middle = np.nansum(x["to_middle"] * x["start_on"])
        for k in ("own", "other"):
            v = np.nansum(x[f"to_{k}"] * x["start_on"]) / middle if middle > 0 else np.nan
            out[f"then_{k}_{name}"] = round(float(v), 4)
    for kind, y in (("taught", 0), ("shuffled", 1), ("none", 2)):
        never = got["own"][:, y] == 0
        out[f"never_{kind}"] = round(float(never.mean()), 4)
        for k in SHARES:
            v = got[k][:, y][never]
            v = v[~np.isnan(v)]
            out[f"strict_{k}_{kind}"] = round(float(v.mean()), 4) if len(v) else float("nan")
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--root", type=Path, required=True, help="the wirings of the main run")
    p.add_argument("--jobs", type=int, default=4)
    a = p.parse_args()
    found = sorted(a.root.glob("topology*/summary.json"))
    dirs = [d.parent for d in found if json.loads(d.read_text())["usable"]]
    with Pool(a.jobs) as pool:
        rows = pool.map(wiring, dirs, chunksize=1)
    col = {k: np.array([r[k] for r in rows], float) for k in rows[0] if k != "topology"}
    summary: dict[str, Any] = {"wirings": len(rows)}
    for name in ("silent", "up"):
        kinds = ("both", "only_first", "only_second", "neither")
        n = {k: col.pop(f"{k}_{name}").sum() for k in kinds}
        total = sum(n.values())
        summary[f"read_{name}"] = int(total)
        summary |= {f"{k}_{name}": round(float(v / total), 4) for k, v in n.items()}
    summary |= {k: amount.interval(x[~np.isnan(x)], 0.95) for k, x in col.items()}
    a.out.mkdir(parents=True, exist_ok=True)
    text = json.dumps(rows, indent=1).replace("NaN", "null")
    (a.out / "wirings.json").write_text(text + "\n")
    shown = order.exp1.shown
    command = f"python research/spontaneous-recall/code/cue_where.py --out {shown(a.out)}"
    extra = {"theme": "spontaneous-recall", "command": f"{command} --root {shown(a.root)}"}
    extra |= {
        "raw": [f"{shown(d)}/raw.npz" for d in dirs],
        "seeds": list(range(*cue.SEEDS)),
        "config": {"up": UP, "answers": cue.ANSWERS, "level": 0.95},
    }
    order.record(a.out, summary, extra)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
