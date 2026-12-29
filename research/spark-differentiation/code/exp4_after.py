"""Numbers of experiment 4 looked at after the run (no lines were set for them).

    python code/exp4_after.py        (from research/spark-differentiation)

Does the answer hang on one role or on a few wirings? And how much of all differences between
units comes from the first, from the second experience and from the luck of one life?
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from exp3 import load  # noqa: E402
from exp4 import CASES, PLACE, N, parts  # noqa: E402
from lab import ROLES  # noqa: E402
from run import causes_two_labs  # noqa: E402


def main() -> None:
    out = HERE.parent / "results" / "exp4"
    got, _ = load(out / "raw.npz")
    tops, seeds = (sorted({k[i] for k in got}) for i in (1, 2))
    p = {t: parts(got, t, seeds) for t in tops}
    idx = np.random.default_rng(6).integers(0, len(tops), (4000, len(tops)))
    idx = np.concatenate([np.arange(len(tops))[None], idx])
    weight = 1 / np.mean([p[t]["start"] for t in tops], 0)
    m: dict[str, float] = {}

    def put(name: str, draws: np.ndarray) -> None:
        low, high = np.quantile(draws[1:], [0.025, 0.975])
        m[name], m[f"{name}_low"], m[f"{name}_high"] = float(draws[0]), float(low), float(high)
        print(f"{name:40s} {m[name]:.3f} [{low:.3f}, {high:.3f}]")

    for c in CASES[1:]:
        top, low = (np.array([p[t][f"{k}_{c}"] for t in tops]) for k in ("first_in_same", "same"))
        a, b = top[idx].mean(1), low[idx].mean(1)
        for j, role in enumerate(ROLES):
            put(f"first_decides_{role}_{c}", a[:, j] / b[:, j])
        for j, role in enumerate(ROLES):
            w = np.where(np.arange(N) == j, 0, weight)
            put(f"first_decides_without_{role}_{c}", (a * w).sum(1) / (b * w).sum(1))
        each = (top * weight).sum(1) / (low * weight).sum(1)
        m[f"wirings_above_0_{c}"] = float((each > 0).sum())
        m[f"wirings_above_half_{c}"] = float((each > 0.5).sum())
        print(c, "per wiring", each.round(2))
        for t, v in zip(tops, each, strict=True):
            m[f"first_decides_wiring_{t}_{c}"] = float(v)
        halves = [{t: parts(got, t, h) for t in tops} for h in (seeds[::2], seeds[1::2])]
        halves = [[(q[t][f"first_in_same_{c}"] * weight).sum() / (q[t][f"same_{c}"] * weight).sum()
                   for t in tops] for q in halves]  # fmt: skip
        ranks = [np.argsort(np.argsort(h)) for h in halves]  # is it a trait of the wiring?
        m[f"wirings_again_{c}"] = float(np.corrcoef(*ranks)[0, 1])
        print(c, "rank correlation of the wirings, odd and even seeds", m[f"wirings_again_{c}"])
        pairs = {"same": ("LL", "RR"), "swapped": ("LR", "RL"),
                 "only_first_differs": ("LL", "RL"), "quiet": ("LQ", "RQ")}  # fmt: skip
        for name, lives in pairs.items():
            share = []
            for t in tops:
                labs = [np.stack([[got[c, t, s, x][k][:, :N] for x in lives] for s in seeds])
                        for k in ("first", "second")]  # fmt: skip
                q = causes_two_labs(*labs)
                share.append(q[1] / sum(q[:3]))
            put(f"share_{name}_{c}", np.array(share)[idx].mean(1))
    share = []
    for t in tops:
        labs = [np.stack([[got["start", t, s, x][k][:, :N] for x in PLACE] for s in seeds])
                for k in ("first", "second")]  # fmt: skip
        q = causes_two_labs(*labs)
        share.append(q[1] / sum(q[:3]))
    put("share_start", np.array(share)[idx].mean(1))
    (out / "after.json").write_text(json.dumps(m, indent=1) + "\n")


if __name__ == "__main__":
    main()
