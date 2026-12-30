"""Experiment 5, looked at after the run (no line was set for these): in how many wirings, what is
left of the first experience in the roles, and the numbers without the largest wirings.

    python research/early-experience/code/regular_look.py research/early-experience/results/exp5
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from regular import ARM_NAMES, MOMENTS, births, sizes  # noqa: E402


def main() -> None:
    per = json.loads((Path(sys.argv[1]) / "result.json").read_text())["per_wiring"]
    n, keys = len(per), list(next(iter(per.values())))
    got = {tuple(k.split("_")): np.array([v[k] for v in per.values()]) for k in keys}
    idx = np.random.default_rng(7).integers(0, n, (4000, n))
    total = {a: got[a, "links"].sum(2) for a in ARM_NAMES}
    for b in ("none", "steady"):
        more = (total["regular"][:, 1:] > total[b][:, 1:]).sum(0)
        print(f"regular: wirings of {n} with more than {b}, experiences 2 to 4:", more)
    x = got["regular", "moments"].sum(0)
    print("units born", dict(zip(MOMENTS, x[:, 0].astype(int).tolist(), strict=True)))
    print("share of what units keep of their own experience",
          dict(zip(MOMENTS, (x[:, 1] / x[:, 1].sum()).round(2).tolist(), strict=True)))  # fmt: skip
    first = [int(np.sort(births(int(t), "regular"))[0]) for t in per]
    print("poke of the first birth: from", min(first), "to", max(first))
    new, every = got["regular", "links"][:, 1:, 1:].sum(2), total["regular"][:, 1:]
    print("share of experiences 2 to 4 in the newborns", (new.mean(0) / every.mean(0)).round(2))

    def numbers_of(rows: np.ndarray) -> dict[str, np.ndarray]:
        return sizes({k: v[rows].mean(1) for k, v in got.items()})

    boot = numbers_of(np.concatenate([np.arange(n)[None], idx]))
    for k in ("roles_first_kept_steady", "roles_first_kept_regular", "roles_later_none",
              "roles_later_steady", "roles_later_regular"):  # fmt: skip
        print(k, boot[k][0].round(2), np.quantile(boot[k][1:], [0.025, 0.975]).round(2))
    small = np.sort(np.argsort(total["regular"][:, 1:].mean(1))[:-3])[None]
    print("without the three wirings with the largest marks:")
    few = numbers_of(small)
    for k in (*(f"links_regular_{k}" for k in (2, 3, 4)), "links_regular_over_steady",
              "links_first_kept_regular", "own_during_minus_before",
              "own_last_over_first"):  # fmt: skip
        print("  ", k, round(few[k][0], 2))


if __name__ == "__main__":
    main()
