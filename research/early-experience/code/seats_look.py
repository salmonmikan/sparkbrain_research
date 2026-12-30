"""early-experience, experiment 8, looked at after the run (no lines; not evidence).

    python code/seats_look.py        (from research/early-experience)

What one unit holds, in how many wirings each difference points the same way, how the births and
the seats are spread over the six experiences, and the numbers without the strongest traces.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from notice import LONG, TURN, load  # noqa: E402
from seats import ARM_NAMES, FRESH, ROWS, SEATS, SHORT, leans  # noqa: E402
from supply import wiring  # noqa: E402

RARE, LATE = [0, 3], [1, 4]


def ratio(a: np.ndarray, b: np.ndarray) -> str:
    """Over the wirings, with the 95% interval of drawing them again."""
    idx = np.random.default_rng(7).integers(0, len(a), (4000, len(a)))
    low, high = np.quantile(a[idx].mean(1) / b[idx].mean(1), [0.025, 0.975])
    return f"{a.mean() / b.mean():.2f} [{low:.2f}, {high:.2f}]"


def when_born(raw: dict, arm: str, rows: np.ndarray, use: list[int], k: int) -> np.ndarray:
    """Units for experience ``k`` still in their seats, born in the rest before it / in its first /
    in its second minute: wirings x 3 x (how many, what they hold)."""
    out = np.zeros((len(raw["wirings"]), 3, 2))
    for i, t in enumerate(raw["wirings"]):
        w = wiring(t)
        unit = w.dst[w.in_idx] - w.n_grid
        new = (unit >= 0) & (unit < SEATS)
        got = [raw["lives"][t, s, "pairs"][0][..., new].astype(float) for s in raw["seeds"]]
        other, _ = leans(w, np.array(got))
        for s, noise in enumerate(raw["seeds"]):
            links, births = raw["lives"][t, noise, arm]
            for n in use:
                along = np.bincount(unit[new], links[n][new].astype(float) * other[s], SEATS)
                at = {int(seat): int(b) for b, seat in births[n] if b >= 0}  # the last one there
                for seat, b in at.items():
                    if 1 + (b - LONG) // TURN != k:
                        continue
                    part = 0 if b < TURN * k else 1 + int(b - TURN * k >= LONG / 2)
                    out[i, part] += 1, 2 * along[seat] * (1 if rows[n][k] == 0 else -1)
    return out / len(raw["seeds"]) / len(use)


def main() -> None:
    path = Path(sys.argv[1] if len(sys.argv) > 1 else "results/exp8/result.json")
    per = json.loads(path.read_text())["per_wiring"]
    v = {k: np.array([w[k] for w in per.values()]) for k in (*ARM_NAMES, *SHORT, "one")}
    one = v["one"]
    r = {f"rare_{a}": v[a][:, RARE, 2].mean(1) for a in ARM_NAMES}
    r |= {f"late_{a}": v[a][:, LATE, 5].mean(1) for a in ARM_NAMES}
    r |= {a: v[a][:, :, 2].mean(1) for a in SHORT}

    print("held by one unit (told = 1)")
    for k in ("late_noticed", "late_regular", "fresh_noticed", "fresh_regular", "rare_stop"):
        print(f"  {k:15s}", ratio(r[k][:, 2], r[k][:, 1] * one.mean()))
    print("  rare_noticed   ", ratio(r["rare_noticed"][:, 2], r["rare_noticed"][:, 1] * one.mean()))

    print("wirings, of", len(one))
    held = {k: x[:, 2] / one.mean() for k, x in r.items()}
    for a, b in (("late_noticed", "late_regular"), ("late_noticed", "fresh_noticed"),
                 ("rare_noticed", "rare_regular"), ("fresh_noticed", "rare_noticed")):  # fmt: skip
        print(f"  {a} > {b}:", int((held[a] > held[b]).sum()))
    print("  late_noticed > 0:", int((held["late_noticed"] > 0).sum()))
    print("  rare: a unit is left", int((r["rare_noticed"][:, 1] > 0).sum()))

    print("noticed, units born for each experience, and left")
    for name, rows in (("rare", RARE), ("late", LATE), ("same", [2, 5])):
        x = v["noticed"][:, rows].mean((0, 1))
        print(f"  {name}", x[:, 0].round(1).tolist(), x[:, 1].round(1).tolist())

    raw = load(path.parent / "lives.npz")
    print("born in the rest before / first minute / second minute: units, one unit holds")
    for name, arm, rows, use, k in (("fresh", "fresh_noticed", FRESH, [0, 1], 2),
                                    ("late", "noticed", ROWS, LATE, 5),
                                    ("fresh, regular", "fresh_regular", FRESH, [0, 1], 2),
                                    ("late, regular", "regular", ROWS, LATE, 5)):  # fmt: skip
        x = when_born(raw, arm, rows, use, k)
        print(f"  {name:15s}", x[..., 0].mean(0).round(1).tolist(),
              [ratio(x[:, j, 1], x[:, j, 0] * one.mean()) for j in range(3)])  # fmt: skip

    keep = np.argsort(one)[:-3]
    m = one[keep].mean()
    print("without the 3 wirings with the strongest traces")
    for k in ("late_noticed", "late_regular", "fresh_noticed", "rare_noticed"):
        print(f"  {k:15s} {r[k][keep, 2].mean() / m:.2f}")


if __name__ == "__main__":
    main()
