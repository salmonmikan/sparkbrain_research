"""Counted after the fact: which wirings lose the scene in experiment 11."""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import numpy as np
from slips import quantities

HERE = Path(__file__).resolve().parents[1] / "results"


def main() -> None:
    rows: dict[str, list] = {}
    for part in ("exp11_a", "exp11_b"):
        with gzip.open(HERE / part / "raw.jsonl.gz", "rt") as lines:
            for line in lines:
                row = json.loads(line)
                rows.setdefault(row["arm"], []).append(quantities(row))
    keys = ("turn_4", "stay_5", "turn_first_5", "best_turn_4")
    for arm in ("found", "calm", "still"):
        got = {k: np.array([q[k] for q in rows[arm]]) for k in (*keys, "mixed", "short", "seats")}
        for name, mask in (
            ("no mixed seat", got["mixed"] == 0),
            ("one", got["mixed"] == 1),
            ("two or more", got["mixed"] > 1),
        ):
            if mask.any():
                print(
                    arm,
                    name,
                    int(mask.sum()),
                    {k: round(float(got[k][mask].mean()), 2) for k in keys},
                )
        low = got["stay_5"] < 0.5
        print(
            arm,
            "stay_5 < .5:",
            int(low.sum()),
            "with a mixed seat",
            int((low & (got["mixed"] > 0)).sum()),
        )
        print(arm, "range turn_4", np.round(np.percentile(got["turn_4"], [0, 25, 50, 75, 100]), 2))
        print(
            arm,
            "corr mixed~stay_5",
            round(float(np.corrcoef(got["mixed"], got["stay_5"])[0, 1]), 2),
        )


if __name__ == "__main__":
    main()
