"""Looked at after experiment 13, not part of its lines: how often does the whole field keep
firing hard after a poke, do the lines hold without those pokes, and is what stays behind in the
poked place only?

python research/spontaneous-recall/code/fatigue_seen.py --out DIR --root EXP13/main
"""

import argparse
import json
from pathlib import Path
from typing import Any

import fatigue
import numpy as np
from recall import order

HARD = fatigue.amount.weaker.HIGH_HZ * fatigue.BIN_MS / 1000  # spikes per unit and bin


def one(raw: dict[str, Any]) -> dict[str, float]:
    """One wiring, taught order only, mean of the two directions."""
    spikes, ev = raw["spikes"].astype(float), raw["onsets"].astype(int)
    n, sizes = len(raw["owner"]), [(raw["owner"] == j).sum() for j in raw["who"]]
    # arm, life, form, repetition, poked: at or above 50 Hz in every bin from 50 to 200 ms
    hard = (spikes.sum(-1)[..., fatigue.BEHIND.start :] >= HARD * n).all(-1)
    out: dict[str, float] = {}
    for i, form in enumerate(fatigue.FORMS):
        out[f"hard_rest_{form}"] = float(hard[:, :, i, :, 0].mean())
        out[f"hard_shuffled_{form}"] = float(hard[2, :, i, :, 1:].mean())
        got = []
        for path in fatigue.PATHS:
            a, p = fatigue.ARMS.index(path), fatigue.POKED.index(path[0])
            # the same pokes for every form: none of the forms kept the field firing hard
            calm = ~hard[a][:, :, :, [0, p]].any((1, 3))
            x = ev[(ev[:, 0] == a) & (ev[:, 2] == i) & (ev[:, 4] == p)]
            x = x[calm[x[:, 1], x[:, 3]]]
            rows = np.column_stack([x[:, 1] * fatigue.REPS + x[:, 3], x[:, 5], x[:, 6]])
            ran = fatigue.through(rows, path)[1] / calm.sum() if calm.any() else np.nan
            extra = (spikes[a, :, i, :, p] - spikes[a, :, i, :, 0])[:, :, fatigue.BEHIND].sum(2)
            k = "LMR".index(path[0])
            quiet = extra[calm][:, k].mean() / sizes[k] if calm.any() else np.nan
            rest = extra[..., 3].mean() / (n - sum(sizes))
            got.append([hard[a, :, i, :, p].mean(), calm.mean(), ran, quiet, rest])
        names = ("hard", "calm", "through_calm", "stays_calm", "elsewhere")
        out |= {f"{k}_{form}": float(v) for k, v in zip(names, np.mean(got, 0), strict=True)}
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--root", type=Path, required=True)
    a = p.parse_args()
    rows, seen, files = [], [], []
    for f in sorted(a.root.glob("topology*/summary.json")):
        row = json.loads(f.read_text())
        if not row["usable"] or len(rows) == fatigue.NEEDED:
            continue
        rows.append(row)
        with np.load(f.parent / "raw.npz") as z:
            seen.append(one(dict(z)))
        files += [order.exp1.shown(f), f"{order.exp1.shown(f.parent)}/raw.npz"]

    def col(k: str, of: list[dict[str, Any]] = seen) -> np.ndarray:
        return np.array([r[k] for r in of], float)

    def mean(x: np.ndarray) -> list[float]:
        return fatigue.amount.interval(x[~np.isnan(x)], fatigue.LEVEL)

    out: dict[str, Any] = {k: round(float(np.nanmean(col(k))), 4) for k in seen[0]}
    out["wirings_with_calm_pokes"] = int((~np.isnan(col("through_calm_as_is"))).sum())
    for form in ("none", "none_late", "double"):
        for k in ("hard", "through_calm", "stays_calm", "elsewhere"):
            out[f"{k}_{form}_minus"] = mean(col(f"{k}_{form}") - col(f"{k}_as_is"))
        for k in ("through", "stays"):
            d = col(f"{k}_{form}_own", rows) - col(f"{k}_as_is_own", rows)
            out[f"{k}_{form}_lowest"], out[f"{k}_{form}_highest"] = float(d.min()), float(d.max())
            out[f"wirings_{k}_{form}"] = int(
                (d > fatigue.MORE).sum() if k == "stays" else (abs(d) < fatigue.SAME).sum()
            )
    command = "python research/spontaneous-recall/code/fatigue_seen.py"
    command += f" --out {order.exp1.shown(a.out)} --root {order.exp1.shown(a.root)}"
    a.out.mkdir(parents=True, exist_ok=True)
    order.record(
        a.out, out, {"theme": "spontaneous-recall", "command": command, "seeds": [], "raw": files}
    )
    print(json.dumps(out))


if __name__ == "__main__":
    main()
