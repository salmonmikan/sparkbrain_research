"""Experiment 4, looked at after the run (no line was set for these): where the marks of each
experience sit, in how many wirings, and what is left of the first one in the roles.

    python research/early-experience/code/supply_look.py research/early-experience/results/exp4
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from supply import ARM_NAMES, sizes  # noqa: E402


def main() -> None:
    per = json.loads((Path(sys.argv[1]) / "result.json").read_text())["per_wiring"]
    arms, n = ("one", *ARM_NAMES), len(per)
    got = {(a, k): np.array([v[f"{a}_{k}"] for v in per.values()])
           for a in arms for k in ("links", "roles", "spread")}  # fmt: skip
    idx = np.random.default_rng(7).integers(0, n, (4000, n))
    one = got["one", "links"][:, 0, 0].mean()
    np.set_printoptions(precision=2, suppress=True)
    for a in ARM_NAMES:
        print(f"{a}: experience x (old units, birth 1, 2, 3)")
        print(got[a, "links"].mean(0) / one)
    x = got["steady", "links"]
    for k in (1, 2, 3):
        own, every = x[:, k, k], x[:, k].sum(1)
        ends = np.quantile(own[idx].mean(1) / every[idx].mean(1), [0.025, 0.975])
        print(f"steady, experience {k + 1}: share in its own newborns",
              round(own.mean() / every.mean(), 2), ends.round(2))  # fmt: skip
    total = {a: got[a, "links"].sum(2) for a in ARM_NAMES}
    for a in ("steady", "steady_guarded"):
        for b in ("none", "once"):
            more = (total[a][:, 1:] > total[b][:, 1:]).sum(0)
            print(f"{a}: wirings of {n} with more than {b}, experiences 2 to 4:", more)

    def numbers_of(rows: np.ndarray) -> dict[str, np.ndarray]:
        return sizes({k: v[rows].mean(1) for k, v in got.items()})

    every = numbers_of(np.concatenate([np.arange(n)[None], idx]))
    for a in ("once", "steady", "steady_guarded"):
        r = every[f"roles_{a}_1"] / every["roles_none_1"]
        print(f"roles of the first experience, {a} / none", round(r[0], 2),
              np.quantile(r[1:], [0.025, 0.975]).round(2))  # fmt: skip
    small = np.sort(np.argsort(total["steady"][:, 1:].mean(1))[:-3])[None]
    print("without the three wirings with the largest marks:")
    few = numbers_of(small)
    for k in (*(f"links_steady_{k}" for k in (2, 3, 4)), "links_first_kept_steady",
              "links_last_over_short", "roles_later_steady_minus_none"):  # fmt: skip
        print("  ", k, round(few[k][0], 2))


if __name__ == "__main__":
    main()
