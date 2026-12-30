"""spark-differentiation, experiment 10: numbers looked at after the run. No lines, no claims.

    python code/exp10_after.py results/exp10

In the field ``rule`` all four lives were lived (LL, LR, RL, RR), so the first and the later
experience can be told apart at equal age. ``tilt`` is how much more of the answer left than of the
answer right is lost without a group; ``first`` and ``later`` are what turning round that
experience alone, with the other held, does to it (half the difference).
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from exp9 import COUNTS, TWINS  # noqa: E402


def effects(cut: np.ndarray, idx: np.ndarray) -> dict[str, np.ndarray]:
    """cut: wirings x seeds x lives (LL, LR, RL, RR) x (left, right, both again without)."""
    c = cut.mean(1)[idx].mean(1)
    tilt = np.diff(c[..., 2:] / c[..., :2], axis=-1)[..., 0]  # lost left - lost right
    ll, lr, rl, rr = np.moveaxis(tilt, -1, 0)
    return {"first": (ll + lr - rl - rr) / 4, "later": (ll + rl - lr - rr) / 4}


def main() -> None:
    raw = np.load(Path(sys.argv[1]) / "raw.npz")
    n = len(raw["cut_elder_rule"])
    idx = np.random.default_rng(11).integers(0, n, (4000, n))
    idx = np.concatenate([np.arange(n)[None], idx])
    for c in COUNTS:
        e = {k: effects(raw[f"cut_{c}{k}_rule"].astype(float), idx) for k in TWINS}
        rows = {f"{k} {x}": e[k][x] for k in TWINS for x in ("first", "later")}
        rows["elder - young, first"] = e["elder"]["first"] - e["young"]["first"]
        rows["young - elder, later"] = e["young"]["later"] - e["elder"]["later"]
        for name, v in rows.items():
            low, high = np.quantile(v[1:], [0.025, 0.975])
            print(f"{c or 'old_'}{name}: {v[0]:.3f} [{low:.3f}, {high:.3f}]")


if __name__ == "__main__":
    main()
