"""early-experience, experiment 9, looked at after the run (no lines; not evidence).

    python code/keep_look.py        (from research/early-experience)

Whose units sit in the seats at the end, in how many wirings the differences point the same way,
what one unit holds, how clearly ``tag`` tells the rare experience, and the numbers without the
strongest traces.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from keep import MAIN, SAME, SEATS, TIMES, load  # noqa: E402

RARE, LATE = [0, 2], [1, 3]


def ratio(a: np.ndarray, b: np.ndarray) -> str:
    """Over the wirings, with the 95% interval of drawing them again."""
    idx = np.random.default_rng(7).integers(0, len(a), (4000, len(a)))
    low, high = np.quantile(a[idx].mean(1) / b[idx].mean(1), [0.025, 0.975])
    return f"{a.mean() / b.mean():.2f} [{low:.2f}, {high:.2f}]"


def main() -> None:
    out = Path(__file__).resolve().parents[1] / "results" / "exp9"
    each = json.loads((out / "result.json").read_text())["per_wiring"]
    v = {a: np.array([w[a] for w in each.values()]) for a in (*MAIN, "fresh", "one")}
    one = v["one"]
    print("one unit, over the wirings (x1000):", (one * 1000).round(0).tolist())
    print("units in their seats at the end, by the experience they were born for")
    for a in MAIN:
        print(f"  {a:7s} rare {v[a][:, RARE, :, 1].mean((0, 1)).round(1)}"
              f"  late {v[a][:, LATE, :, 1].mean((0, 1)).round(1)}")  # fmt: skip
    rare = {a: v[a][:, RARE, SAME, 2].mean(1) for a in MAIN}
    late = {a: v[a][:, LATE, TIMES - 1, 2].mean(1) for a in MAIN}
    fresh = v["fresh"][:, :, SAME, 2].mean(1)
    print("wirings:", len(one))
    for a in MAIN:
        print(f"  {a:7s} rare > 0: {(rare[a] > 0).sum()}, > lot: {(rare[a] > rare['lot']).sum()};"
              f" late > 0: {(late[a] > 0).sum()}, > oldest: {(late[a] > late['oldest']).sum()};"
              f" late / oldest {ratio(late[a], late['oldest'])}")  # fmt: skip
    print("the rare units of tag, end / just after:", ratio(rare["tag"], fresh))
    print("tag - least: rare", ratio(rare["tag"] - rare["least"], one),
          " late", ratio(late["tag"] - late["least"], one))  # fmt: skip
    print("held by one rare unit still seated:", ", ".join(
        f"{a} {ratio(rare[a] / one.mean(), v[a][:, RARE, SAME, 1].mean(1))}"
        for a in ("idle", "least", "tag", "roomy")))  # fmt: skip
    strong = np.argsort(one)[:-3]
    for a in ("tag", "roomy"):
        print(f"without the 3 strongest wirings: {a} rare {ratio(rare[a][strong], one[strong])}"
              f" late {ratio(late[a][strong], one[strong])}")  # fmt: skip
    raw = load(out / "lives.npz")
    marks = []  # the mark of the rare units, and the highest of the others, per life
    for (t, s, a), x in raw["lives"].items():
        if a == "tag":
            for row in RARE:
                births, tag = x[1][row], x[2][row][3]
                last = {int(seat): int(b) for b, seat in births if b >= 0}
                k = np.array([1 + (last[i] - 240) // 560 for i in range(SEATS)])
                marks.append((t, s, row, (k == SAME).sum(), *(tag[k == j].mean() if (k == j).any()
                              else np.nan for j in (SAME, TIMES - 1))))  # fmt: skip
    m = np.array(marks)
    print("lives in which tag kept all six:", (m[:, 3] == 6).sum(), "of", len(m))
    print("mark of the rare units: lowest, middle:", np.nanmin(m[:, 4]).round(2),
          np.nanmedian(m[:, 4]).round(2), "; of the last usual ones: middle, highest:",
          np.nanmedian(m[:, 5]).round(2), np.nanmax(m[:, 5]).round(2))  # fmt: skip


if __name__ == "__main__":
    main()
