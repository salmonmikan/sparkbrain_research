"""early-experience, experiment 7, looked at afterwards (no lines, not evidence).

    python code/familiar_look.py results/exp7/result.json        (from research/early-experience)

How narrowly line 1 was missed, whether single wirings carry lines 2 to 4, whether a unit takes in
as much when many are born for the new experience, and what the earlier experiences lose by it.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from familiar import ALIKE, ARM_NAMES, NEW_LAST, sizes  # noqa: E402


def main() -> None:
    per = json.loads(Path(sys.argv[1]).read_text())["per_wiring"]
    every = {a: np.array([w[a] for w in per.values()]) for a in (*ARM_NAMES, "borrowed")}
    n = len(per)
    idx = np.random.default_rng(7).integers(0, n, (4000, n))
    idx = np.concatenate([np.arange(n)[None], idx])
    m = {a: v[idx].mean(1) for a, v in every.items()}
    one = m["steady"][..., 2][:, ~NEW_LAST, 1:].mean((1, 2)) / 6

    def say(name: str, v: np.ndarray) -> None:
        low, high = np.quantile(v[1:], [0.025, 0.975])
        print(f"{name:52s}{v[0]:7.3f} [{low:.3f}, {high:.3f}]")

    s = sizes(m)
    for k in ("held_noticed_over_regular", "last_born_new_over_alike"):
        say(k, s[k])
    for k in range(1, 4):
        say(f"experience {k + 1}: held, noticed over regular",
            s[f"held_noticed_{k + 1}"] / s[f"held_regular_{k + 1}"])  # fmt: skip
    # one unit: what all born for the fourth hold, over how many were born for it (rest included)
    for a, rows in (("steady", NEW_LAST), ("regular", NEW_LAST), ("noticed", NEW_LAST),
                    ("borrowed", slice(None)), ("noticed", ALIKE), ("steady", ALIKE)):  # fmt: skip
        v = m[a][:, rows, 3].mean(1)
        what = "alike" if rows is ALIKE else "new"
        say(f"fourth, {what}: units born for it, {a}", v[:, 0])
        say(f"fourth, {what}: held per unit, {a}", v[:, 2] / v[:, 0] / one)
    # experiences 2 and 3 after a fourth that was new, over after one that was alike
    for a in ARM_NAMES:
        old = m[a][..., 1:3, 2].sum(2)
        ratio = old[:, NEW_LAST].mean(1) / old[:, ALIKE].mean(1)
        say(f"held of 2 and 3 after new / alike, {a}", ratio)
    old = m["borrowed"][..., 1:3, 2].sum(2).mean(1)
    alike = m["noticed"][..., 1:3, 2].sum(2)[:, ALIKE].mean(1)
    say("held of 2 and 3 after new / alike, borrowed", old / alike)
    each = {a: v[..., 2] for a, v in every.items()}
    apart = {a: v[:, ~NEW_LAST, 1:].sum((1, 2)) for a, v in each.items() if a != "borrowed"}
    born = every["noticed"][..., 1][:, :, 3]
    print("wirings of", n, ": more units for the new",
          int((born[:, NEW_LAST].mean(1) > born[:, ALIKE].mean(1)).sum()),
          "| new holds more than borrowed",
          int((each["noticed"][:, NEW_LAST, 3].mean(1) > each["borrowed"][:, :, 3].mean(1)).sum()),
          "| all held more than regular",
          int((apart["noticed"] > apart["regular"]).sum()))  # fmt: skip
    for side, row in (("LLLR", -2), ("RRRL", -1)):
        print(side, "born in the fourth", born[:, row].mean().round(2),
              "held", (each["noticed"][:, row, 3].mean() / one[0]).round(2),
              "borrowed", (each["borrowed"][:, row + 2, 3].mean() / one[0]).round(2))  # fmt: skip
    big = np.argsort(apart["steady"])[:-3]
    t = sizes({a: v[big].mean(0)[None] for a, v in every.items()})
    print("without the three largest wirings:")
    for k in (
        "held_noticed_over_regular",
        "last_born_new_over_alike",
        "last_held_new_noticed_minus_regular",
        "last_held_new_noticed_minus_borrowed",
    ):
        print("   ", k, round(float(t[k][0]), 2))


if __name__ == "__main__":
    main()
