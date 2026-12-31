"""early-experience, experiment 10, looked at after the run (no lines; not evidence).

    python code/many_look.py        (from research/early-experience)

How the six seats were shared, life by life; what one unit holds; in how many wirings both rare
experiences are left; and the numbers without the strongest traces. Written before the numbers of
the run were seen, but for the part on the one that less is held of.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from keep_look import ratio  # noqa: E402
from many import AT, LONG, MAIN, SOME, TURN, by_life, load, wiring  # noqa: E402


def main() -> None:
    out = Path(__file__).resolve().parents[1] / "results" / "exp10"
    each = json.loads((out / "result.json").read_text())["per_wiring"]
    v = {a: np.array([w[a] for w in each.values()]) for a in next(iter(each.values()))}
    one = v["one"]
    print("wirings:", len(one), " one unit (x1000):", (one * 1000).round(0).tolist())
    raw = load(out / "lives.npz")["lives"]
    for a in MAIN:
        seats: Counter[tuple[int, int]] = Counter()
        for (_, _, arm), x in raw.items():
            for births in x[1] if arm == a else ():
                last = {int(seat): 1 + (int(b) - LONG) // TURN for b, seat in births if b >= 0}
                seats[tuple(sum(k == at for k in last.values()) for at in AT)] += 1
        n = sum(seats.values())
        both = sum(c for s, c in seats.items() if min(s) >= SOME)
        print(f"{a:7s} both there in {both} of {n} lives; units (first, second):",
              ", ".join(f"{s}: {c}" for s, c in seats.most_common(6)))  # fmt: skip
        got = v[a][:, :2, 1]
        print(f"        wirings: first > 0 {(got[:, 0] > 0).sum()}, second > 0"
              f" {(got[:, 1] > 0).sum()}, both {(got > 0).all(1).sum()}")  # fmt: skip
        if a != "oldest":
            for n, name in enumerate(("first", "second")):
                new = v[f"{a}_{n}"][:, n, 1]
                a_unit = ratio(got[:, n] / one.mean(), v[a][:, n, 0])
                print(f"        {name}: held by one unit {a_unit},"
                      f" over its own just after {ratio(got[:, n], new)}")  # fmt: skip
    whole = load(out / "lives.npz")
    less: dict[str, list[float]] = {a: [] for a in MAIN}  # of the two, the one less is held of
    for t in whole["wirings"]:
        w = wiring(t)
        unit = w.dst[w.in_idx] - w.n_grid
        unit = unit[unit >= 0]
        pairs = np.array([raw[t, s, "pairs"][0] for s in whole["seeds"]]).astype(float)
        for a in MAIN:
            links, births = (np.array([raw[t, s, a][i] for s in whole["seeds"]]) for i in (0, 1))
            x = by_life(unit, pairs, links.astype(float), births)
            less[a].append(x[:, :, :2, 1].min(2).mean())
    print("held of the one that less is held of, life by life:", ", ".join(
        f"{a} {ratio(np.array(x), one)}" for a, x in less.items()))  # fmt: skip
    print("  share - tag:", ratio(np.array(less["share"]) - np.array(less["tag"]), one))
    weak = np.argsort(one)[:-3]
    for a in ("tag", "share", "best"):
        print(f"without the 3 strongest wirings: {a}", ", ".join(
            f"{name} kept {ratio(v[a][weak, n, 1], v[f'oldest_{n}'][weak, n, 1])}"
            f" new {ratio(v[f'{a}_{n}'][weak, n, 1], v[f'oldest_{n}'][weak, n, 1])}"
            for n, name in enumerate(("first", "second"))))  # fmt: skip
    print("usual units, left and towards L:", {a: v[a][:, 2, :2].mean(0).round(1).tolist()
                                               for a in MAIN})  # fmt: skip


if __name__ == "__main__":
    main()
