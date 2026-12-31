"""early-experience, experiment 11, looked at after the run (no lines; not evidence).

    python code/again_look.py        (from research/early-experience)

How alike the two halves of the lab are; in how many lives both rare experiences are answered; and
the main numbers without the strongest wirings. Written before the numbers of the run were seen.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from again import AT, LIVES, MAIN, load  # noqa: E402
from many import L  # noqa: E402


def main() -> None:
    out = Path(__file__).resolve().parents[1] / "results" / "exp11"
    lives = load(out / "lives.npz")["lives"]
    x = np.concatenate([v[1] for v in lives.values()])  # lives x (all, even noises) x seats
    even, odd = x[:, 1].ravel(), (2 * x[:, 0] - x[:, 1]).ravel()
    print("halves of the lab: r", round(np.corrcoef(even, odd)[0, 1], 3))
    for a in MAIN[1:]:
        own = []
        for (_, _, arm), (born, fires, _) in lives.items():
            if arm == a:
                for n, life in enumerate(LIVES):
                    own.append([(1 if life[k] == L else -1) * fires[n, 0, born[n] == k].sum()
                                for k in AT])  # fmt: skip
        v = np.array(own)
        up = (v > 0).mean(0).round(2).tolist()
        print(f"{a}: of {len(v)} lives, more for the own side: first, second {up},",
              "both", round((v.min(1) > 0).mean(), 2))  # fmt: skip
    each = json.loads((out / "result.json").read_text())["per_wiring"]
    m = {a: np.array([w[a] for w in each.values()]) for a in next(iter(each.values()))}
    for n, name in enumerate(("first", "second")):
        end, new = m["share"][:, n, 1], m[f"oldest_{n}"][:, n, 1]
        keep = np.argsort(end)[:-3]
        print(f"share, {name}: kept without the 3 strongest wirings",
              round(end[keep].mean() / new[keep].mean(), 2),
              " wirings above 0:", int((end > 0).sum()), "of", len(end))  # fmt: skip


if __name__ == "__main__":
    main()
