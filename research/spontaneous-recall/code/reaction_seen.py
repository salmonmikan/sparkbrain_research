"""Looked at after experiment 12, not part of its lines: in how many wirings does each thing hold,
do the lines hang on a few wirings, and which poked place carries the change?

python research/spontaneous-recall/code/reaction_seen.py --out DIR --root EXP12
"""

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import reaction
from recall import order


def by_place(raw: dict[str, Any]) -> np.ndarray:
    """Taught order, 100 ms: whole-field answer of 0-50 ms per poked place (near, middle, far),
    changed part and answer at rest."""
    x = reaction.halves(raw["answers"])
    own = [
        x[:, reaction.ARMS.index(p), :, i, :, 0, :, 0].sum(-1).mean((1, 2))
        for i, p in enumerate(reaction.PATHS)
    ]
    return np.mean(own, 0)  # changed|rest, place


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--root", type=Path, required=True)
    a = p.parse_args()
    rows, places, files = [], [], []
    for d in sorted(a.root.glob("topology*/summary.json")):
        d = d.parent
        row = json.loads((d / "summary.json").read_text())
        if not row["usable"] or len(rows) == reaction.NEEDED:
            continue
        with np.load(d / "raw.npz") as z:
            places.append(by_place(dict(z)))
        rows.append(row)
        files += [f"{order.exp1.shown(d)}/summary.json", f"{order.exp1.shown(d)}/raw.npz"]

    def col(k: str) -> np.ndarray:
        return np.array([r[k] for r in rows])

    own, others = col("middle_100_own"), ("reverse", "shuffled")
    out: dict[str, Any] = {
        "wirings_changed": int((col("share_100_own") > reaction.CHANGED**2).sum()),
        "wirings_middle_less": int((own < -reaction.LESS).sum()),
        "wirings_least_in_taught": int(
            (own < np.minimum(*(col(f"middle_100_{k}") for k in others))).sum()
        ),
    }
    for ms in reaction.DELAYS:
        out[f"median_share_{ms}_own"] = float(np.median(col(f"share_{ms}_own")))
        out[f"root_share_{ms}_own"] = float(np.sqrt(max(col(f"share_{ms}_own").mean(), 0)))
    # summed over wirings: in one wiring the far place hardly answers, so its own ratio is no use
    changed, rest = np.sum(places, 0)
    out |= dict(zip(("near", "middle", "far"), (changed / rest).tolist(), strict=True))
    gap = reaction.amount.interval(col("share_100_own") - col("share_100_shuffled"), reaction.LEVEL)
    out |= dict(zip(("own_over_shuffled", "gap_low", "gap_high"), gap, strict=True))
    # without the two wirings that changed most
    calm = [rows[i] for i in np.argsort(col("share_100_own"))[:-2]]
    out["lines_met_without_top2"] = reaction.over_wirings(calm)["lines_met"]
    command = "python research/spontaneous-recall/code/reaction_seen.py"
    command += f" --out {order.exp1.shown(a.out)} --root {order.exp1.shown(a.root)}"
    a.out.mkdir(parents=True, exist_ok=True)
    order.record(
        a.out, out, {"theme": "spontaneous-recall", "command": command, "seeds": [], "raw": files}
    )
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
