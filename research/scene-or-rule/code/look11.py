"""Counted after the run of experiment 11, from the raw rows alone: no pass lines.

python research/scene-or-rule/code/look11.py [--results DIR] [--out OUT]

For each form, over the 96 wirings: everything that look10 counts, and
old_left_M: share of the given-up pairs whose Sparks still live M minutes after (mean of the lives).
And kin11 - firm11 with its 95% interval, for old_left_M and for what was read after the return; and
the same by how many more pairs of the scene that was away lived in kin11.
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
from typing import Any

import numpy as np
from judge4 import mean
from look9 import look
from look10 import more
from outgrow import quantities

HERE = Path(__file__).resolve().parents[1]
ARMS = ("firm11", "kin11")
BLOCKS = ("a", "b", "c", "d")
AFTER = (5, 10, 15, 20, 30)  # minutes
READ = ("regain_first", "regain_knows", "away_third", "stay_third", "away_told")


def counted(row: dict[str, Any]) -> dict[str, float]:
    q = quantities(row)
    got = {k: q.get(k, np.nan) for k in (*READ, "away_lives")}
    for m in AFTER:
        ms = m * 60_000
        old = [x[2] is None or x[2] >= x[0] + ms for x in row["old"] if x[0] + ms < row["end"]]
        got[f"old_left_{m}"] = float(np.mean(old)) if old else np.nan
    return got


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    rows: dict[str, list[dict[str, Any]]] = {arm: [] for arm in ARMS}
    for b in BLOCKS:
        with gzip.open(a.results / f"exp11_{b}" / "raw.jsonl.gz", "rt") as f:
            for x in f:
                r = json.loads(x)
                rows[r["arm"]].append(r)
    if [r["seed"] for r in rows["firm11"]] != [r["seed"] for r in rows["kin11"]]:
        raise SystemExit("the two forms are of other wirings")
    lives = {arm: [counted(r) for r in rs] for arm, rs in rows.items()}
    got: dict[str, Any] = {arm: look(rs) | more(rs) for arm, rs in rows.items()}
    for arm in ARMS:
        got[arm] |= {k: mean(np.array([q[k] for q in lives[arm]])) for k in lives[arm][0]}
    diff = {k: np.array([y[k] - x[k] for x, y in zip(lives["firm11"], lives["kin11"], strict=True)])
            for k in lives["firm11"][0]}  # fmt: skip
    got["kin11-firm11"] = {k: mean(x) for k, x in diff.items()}
    gain = np.round(3 * diff["away_lives"]).astype(int)
    got["by_pairs_kept_more"] = {f"{g:+d}": {"lives": int((gain == g).sum())}
                                 | {k: float(np.nanmean(diff[k][gain == g]))
                                    for k in ("regain_first", "away_told")}
                                 for g in np.unique(gain)}  # fmt: skip
    text = json.dumps(got, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
