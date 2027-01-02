"""Looked at after experiment 14, not part of its lines: does the taught order still lose out near
the edge when only the pokes that did not run away are counted (or when all of them are), and
how do fields taught in a shuffled order fare?

python research/spontaneous-recall/code/edge_seen.py --out DIR --root EXP14/main
"""

import argparse
import json
from pathlib import Path
from typing import Any

import edge
import numpy as np
from recall import order


def one(raw: dict[str, Any]) -> dict[str, float]:
    """One wiring. ``calm`` = share of the pokes that did not run away, ``all`` = share of every
    poke, run away or not. Mean of the two directions."""
    spikes, ev = raw["spikes"].astype(float), raw["onsets"].astype(int)
    away = (spikes[..., edge.LATE] >= edge.HARD * len(raw["owner"])).all(-1)
    out: dict[str, float] = {}
    for i, gain in enumerate(edge.GAINS):
        for kind in edge.KINDS:
            got = []
            for path in edge.PATHS:
                a = edge.ARMS.index({"own": path, "reverse": path[::-1]}.get(kind, kind))
                p = edge.POKED.index(path[0])
                calm = ~away[a, :, i, :, p]
                x = ev[(ev[:, 0] == a) & (ev[:, 2] == i) & (ev[:, 4] == p)]
                rows = np.column_stack([x[:, 1] * edge.REPS + x[:, 3], x[:, 5], x[:, 6]])
                quiet = rows[calm[x[:, 1], x[:, 3]]]
                share = edge.through(quiet, path)[1] / calm.sum() if calm.any() else np.nan
                got.append([share, edge.through(rows, path)[1] / calm.size, 1 - calm.mean()])
            for k, v in zip(("calm", "all", "away"), np.mean(got, 0), strict=True):
                out[f"{k}_{gain:g}_{kind}"] = float(v)
        for k in ("calm", "all"):
            ran = out[f"{k}_{gain:g}_own"]
            out[f"{k}_{gain:g}_order"] = ran - out[f"{k}_{gain:g}_reverse"]
            out[f"{k}_{gain:g}_over_shuffled"] = ran - out[f"{k}_{gain:g}_shuffled"]
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--root", type=Path, required=True)
    a = p.parse_args()
    rows, seen, files = [], [], []
    for f in sorted(a.root.glob("topology*/summary.json")):
        row = json.loads(f.read_text())
        if not row["usable"] or len(rows) == edge.NEEDED:
            continue
        rows.append(row)
        with np.load(f.parent / "raw.npz") as z:
            seen.append(one(dict(z)))
        files += [order.exp1.shown(f), f"{order.exp1.shown(f.parent)}/raw.npz"]

    def col(k: str, of: list[dict[str, Any]] = seen) -> np.ndarray:
        return np.array([r[k] for r in of], float)

    def mean(x: np.ndarray) -> list[float]:
        return edge.amount.interval(x[~np.isnan(x)], edge.LEVEL)

    out: dict[str, Any] = {"wirings": len(rows)}
    out |= {k: round(float(np.nanmean(col(k))), 4) for k in seen[0]}
    best, near, usual = edge.BEST, edge.NEAR, edge.USUAL
    for k in ("calm", "all"):
        for what in ("order", "over_shuffled"):
            for name, g in (("best", best), ("usual", usual)):
                d = col(f"{k}_{g}_{what}") - col(f"{k}_{near}_{what}")
                out[f"{k}_{what}_{name}_over_near"] = mean(d)
        for what in ("own", "reverse", "shuffled"):
            d = col(f"{k}_{near}_{what}") - col(f"{k}_{best}_{what}")
            out[f"{k}_{what}_near_over_best"] = mean(d)
    d = col(f"order_{best}", rows) - col(f"order_{near}", rows)
    out["wirings_best_over_near"] = int((d > 0).sum())
    out["best_over_near_lowest"], out["best_over_near_highest"] = float(d.min()), float(d.max())
    d = col(f"order_{best}", rows) - col(f"order_{usual}", rows)
    out["best_over_usual"] = mean(d)
    command = "python research/spontaneous-recall/code/edge_seen.py"
    command += f" --out {order.exp1.shown(a.out)} --root {order.exp1.shown(a.root)}"
    a.out.mkdir(parents=True, exist_ok=True)
    extra = {"theme": "spontaneous-recall", "command": command, "seeds": [], "raw": files}
    order.record(a.out, out, extra)
    print(json.dumps(out))


if __name__ == "__main__":
    main()
